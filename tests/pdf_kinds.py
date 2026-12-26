"""One small invented PDF for each kind of D&D document, with its answer key.

Every word is made up here. A page is drawn and noted down in one move, so the
key is what was printed and nothing else:

    KINDS["spells_2014"]()   {data, pieces, want, say, ...}

    pieces   every run of words on the pages, in reading order. Page numbers,
             running heads and the names of fields ("Casting Time:") are left
             out: a reader may drop the first two and make a field of the last.
    want     {kind: [{name, pieces, cls, features, numbers}]}: what is to be
             found, and the words that belong to each find
    say      what the sentence for the person must match
    maker    how the page is set, for the table

Print the table for this reader or for another one:

    python3 -m tests.pdf_kinds [--reader DIR] [--full] [kind ...]
"""
from __future__ import annotations

import io
import random
import re
import sys
import zlib
from collections import Counter
from contextlib import contextmanager

from reportlab.pdfbase.pdfmetrics import stringWidth

from tests.pdfs import BODY, BOLD, BOTH, ITALIC, SANS, SANS_BOLD, Press, _picture, nth

# Titles in these two, so that a manner can give them another name and other codes.
TITLE, LABEL = SANS_BOLD, "label"

NOUNS = ("lantern kettle orchard bramble anvil harbour thimble quarry ferry meadow chimney ladder saddle barrel cellar compass spindle "
         "pillar gutter ribbon hammer candle basket window furrow bellows trellis cobble hinge mortar pebble rafter shutter tankard "
         "wagon whistle acorn beacon cistern dovecote embers flagstone gable hedgerow inkwell jetty kiln lintel millstone nettle "
         "oar parapet quill rookery sluice turnstile urn vane weir yoke").split()
ADJECTIVES = ("amber brittle crooked dusty eager faded gilded hollow idle jagged knotted lopsided mossy narrow ornate patient quiet "
              "ragged salted tarnished uneven velvet weathered yellowed bitter copper drowsy frosted grey humble ivory leaden muted "
              "northern oaken pale rusted silver tangled wooden").split()
VERBS = ("carries follows gathers hides keeps leaves mends notices opens passes raises shakes touches turns warms watches binds covers "
         "drags empties folds greets holds joins lifts measures outlasts polishes remembers scatters").split()
PLACES = "above across along behind below beneath beside beyond inside near past toward under within".split()


class Words:
    """Sentences that come but once, so that a lost one is missed."""

    def __init__(self, seed):
        self.r = random.Random(seed)

    def thing(self):
        return f"{self.r.choice(ADJECTIVES)} {self.r.choice(NOUNS)}"

    def line(self):
        r = self.r
        end = f"{r.choice(PLACES)} the {self.thing()}"
        return r.choice((f"The {self.thing()} {r.choice(VERBS)} the {self.thing()} {end}.",
                         f"One {self.thing()} {r.choice(VERBS)} every {r.choice(NOUNS)} {end}, and the {self.thing()} {r.choice(VERBS)} it.",
                         f"No {r.choice(NOUNS)} {r.choice(VERBS)} the {self.thing()} until the {self.thing()} {r.choice(VERBS)} one {r.choice(NOUNS)} {end}."))

    def prose(self, n=3):
        return " ".join(self.line() for _ in range(n))

    def rule(self):
        """What a feature or a spell says to the one who uses it."""
        r = self.r
        return (f"You lift the {self.thing()} and choose one creature {r.choice(PLACES)} the {self.thing()}. "
                f"It takes {r.randint(1, 6)}d{r.choice((4, 6, 8))} {r.choice(('cold', 'fire', 'thunder'))} damage from the {self.thing()}. {self.line()}")


# --------------------------------------------------------------------------
# the sheet of paper
# --------------------------------------------------------------------------


class Sheet(Press):
    """A Press that notes what it prints."""

    def __init__(self, seed=1, shadow=False, spaceless=False, ligatures=False, soft=False, jitter=False, creator=None, **more):
        self.pieces, self.want, self.inside = [], {}, []
        self.w = Words(seed)
        super().__init__(seed=seed, **more)
        if creator:
            self.c.setCreator(creator)
        self.shadow, self.spaceless, self.ligatures, self.soft, self.jitter = shadow, spaceless, ligatures, soft, jitter
        self.plain, self.c.drawString = self.c.drawString, self.put
        self.fonts = {}

    def put(self, x, y, text, **more):
        font, size = self.c._fontname, self.c._fontsize
        if self.spaceless:                     # the gap between words is a move, and no letter
            for word in text.split():
                self.plain(x, y, word)
                x += stringWidth(word + " ", font, size)
            return
        if self.soft and re.search(r"[a-z]{2}-$", text):
            text = text[:-1] + "\u00ad"
        if self.ligatures:                     # codes of no use here, given to fi and fl by manner()
            text = text.replace("fi", "\u00ae").replace("fl", "\u00a9")
        if self.jitter:                        # what a program that reads scans lays behind the picture
            for word in text.split():
                t = self.c.beginText(x, y + self.rand.uniform(-0.3, 0.3))
                t.setTextRenderMode(3)
                t.setFont(font, size * self.rand.uniform(0.97, 1.03))
                t.textOut(word + " ")
                self.c.drawText(t)
                x += stringWidth(word + " ", font, size)
            return
        self.plain(x, y, text, **more)
        if self.shadow and font == TITLE:
            self.plain(x + 0.6, y - 0.6, text)

    # -- noting --------------------------------------------------------------

    def note(self, text):
        if re.search(r"\w", text):
            self.pieces.append(text)
            for e in self.inside:
                e["pieces"].append(text)

    @contextmanager
    def entry(self, kind, name, **more):
        e = {"name": name, "pieces": [], **more}
        self.want.setdefault(kind, []).append(e)
        self.inside.append(e)
        yield e
        self.inside.remove(e)

    def words(self, runs, **more):
        """runs: (text, font) or (text, font, LABEL) for what may become a field."""
        for text, _, *label in runs:
            if not label:
                self.note(text)
        super().words([r[:2] for r in runs], **more)

    def title(self, text, size=14, font=TITLE, label="", wide=False, small=False, **more):
        """A title is noted for the page, but not as text of the entry."""
        was, self.inside = self.inside, []
        if wide or small:
            self.note(text)
            self.head(text, size, font, wide=wide, small_caps=small, **more)
        else:
            self.room(8 + size * 1.2 + 40)
            self.y -= 8 if self.y < self.top else 0
            self.words([(label, font, LABEL)] * bool(label) + [(text, font)], size=size, lead=1.1)
            self.y -= 2
        self.inside = was

    def italic(self, *runs):
        self.words([(r, ITALIC) if isinstance(r, str) else (*r, LABEL) for r in runs])
        self.y -= 3

    def field(self, label, text):
        self.words([(label, BOLD, LABEL), (text, self.font)])

    def run_in(self, name, text, font=BOTH):
        self.words([(name + ".", font), (text, self.font)])
        self.y -= 3

    def text(self, *paragraphs):
        for t in paragraphs:
            self.para(t)

    def rows(self, rows, at, label_rows=1, over_pages=False):
        """A table. `over_pages`: it breaks where the page ends, with its head again."""
        size = self.size
        if not over_pages:
            self.room(len(rows) * size * 1.4 + 6)
        self.y -= 4
        for i, row in enumerate(rows):
            if self.y - size * 1.35 < self.edge:
                self.next_col()
                self.y -= 4
                if i >= label_rows:
                    self.line_of(rows[0], at, BOLD)
            self.line_of(row, at, BOLD if i < label_rows else self.font)
            for cell in row:
                self.note(cell)
        self.y -= 6

    def line_of(self, row, at, font):
        self.y -= self.size * 1.35
        for x, cell in zip(at, row):
            self.c.setFont(font, self.size)
            self.c.drawString(self.x + x, self.y, cell)

    def picture(self, x, y, w, h):
        self.c.drawImage(_picture((40, 50)), x, y, w, h)

    def key(self, say=None, **more):
        data = self.done()
        return {"data": manner(data, self.fonts) if self.fonts else data, "pieces": self.pieces, "want": self.want, "say": say, **more}


# --------------------------------------------------------------------------
# the letters of a font: other names, other codes
# --------------------------------------------------------------------------


def manner(data, fonts):
    """Give fonts of a finished PDF other names and other meanings of their codes.

    fonts: {font: (new name, {letter: what the PDF says it is})}. Books are full
    of this: a title font that says "A" is U+F041, or one letter that is "fi"."""
    from pypdf import PdfReader, PdfWriter                                          # noqa: PLC0415
    from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject,    # noqa: PLC0415
                               NumberObject)
    out = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    done = set()
    for page in out.pages:
        for ref in page["/Resources"]["/Font"].values():
            font = ref.get_object()
            base = str(font["/BaseFont"])[1:]
            if id(font) in done or base not in fonts:
                continue
            done.add(id(font))
            name, codes = fonts[base]
            letters = [bytes([b]).decode("cp1252", "replace") for b in range(32, 256)]
            cmap = DecodedStreamObject()
            pairs = [f"<{b + 32:02x}> <{codes.get(ch, ch).encode('utf-16-be').hex()}>" for b, ch in enumerate(letters) if ch != "\ufffd"]
            blocks = "\n".join(f"{len(pairs[i:i + 90])} beginbfchar\n" + "\n".join(pairs[i:i + 90]) + "\nendbfchar" for i in range(0, len(pairs), 90))
            cmap.set_data(("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CMapName /X def\n/CMapType 2 def\n"
                           "1 begincodespacerange\n<00> <ff>\nendcodespacerange\n" + blocks + "\nendcmap\nend\nend").encode())
            look = DictionaryObject({NameObject("/Type"): NameObject("/FontDescriptor"), NameObject("/FontName"): NameObject("/" + name),
                                     NameObject("/Flags"): NumberObject(32), NameObject("/Ascent"): NumberObject(750), NameObject("/Descent"): NumberObject(-250),
                                     NameObject("/CapHeight"): NumberObject(700), NameObject("/ItalicAngle"): NumberObject(0), NameObject("/StemV"): NumberObject(80),
                                     NameObject("/FontBBox"): ArrayObject([NumberObject(n) for n in (-200, -250, 1100, 900)])})
            font.update({NameObject("/BaseFont"): NameObject("/" + name), NameObject("/ToUnicode"): out._add_object(cmap),
                         NameObject("/FirstChar"): NumberObject(32), NameObject("/LastChar"): NumberObject(255),
                         NameObject("/FontDescriptor"): out._add_object(look),
                         NameObject("/Widths"): ArrayObject([FloatObject(stringWidth(ch, base, 1000) if ch != "\ufffd" else 0) for ch in letters])})
    put = io.BytesIO()
    out.write(put)
    return put.getvalue()


def private(first=0x20, last=0x7E):
    return {chr(n): chr(0xF000 + n) for n in range(first, last + 1)}


def turned(data, how):
    """The same pages lying on their side in the file, with the note to turn them."""
    from pypdf import PdfReader, PdfWriter, Transformation                          # noqa: PLC0415
    from pypdf.generic import RectangleObject                                       # noqa: PLC0415
    out = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    for page in out.pages:
        w, h = float(page.mediabox.width), float(page.mediabox.height)
        page.add_transformation(Transformation().rotate(how).translate(*((h, 0) if how == 90 else (0, w))))
        page.mediabox = page.cropbox = RectangleObject((0, 0, h, w))
        page.rotate(how % 360)
    put = io.BytesIO()
    out.write(put)
    return put.getvalue()


# --------------------------------------------------------------------------
# the things a book holds
# --------------------------------------------------------------------------


def spell(p, name, level, school, time="1 action", reach="60 feet", parts="V, S, M (a bent nail)", lasts="1 minute", new=None, size=12, more=1):
    """new: the 2024 way, with the classes that have it."""
    with p.entry("spell", name):
        p.title(name, size)
        if new:
            p.italic((f"Level {level}" if level else "", ITALIC), *([school, f"({new})"] if level else [f"{school} Cantrip ({new})"]))
        elif level:
            p.italic((f"{nth(level)}-level", ITALIC), school)
        else:
            p.italic(school, ("cantrip", ITALIC))
        for label, text in (("Casting Time:", time), ("Range:", reach), ("Components:", parts), ("Duration:", lasts)):
            p.field(label, text)
        p.y -= 3
        p.text(*(p.w.rule() for _ in range(more)))
        if level:
            p.run_in("Using a Higher-Level Spell Slot" if new else "At Higher Levels", f"The damage grows by 1d6 for each slot above the {p.w.thing()}.")


def item(p, name, line, rarity, *more, size=12):
    with p.entry("magic_item", name):
        p.title(name, size)
        p.italic(line + ",", rarity)
        p.text(f"While you hold the {p.w.thing()}, you hear the {p.w.thing()}. {p.w.line()}", p.w.rule())
        for m in more:
            p.rows(m, (0, 60))


def feat(p, name, needs=None, new=None, size=12):
    with p.entry("feat", name):
        p.title(name, size)
        if new:
            p.italic(new, *([f"(Prerequisite: {needs})"] if needs else []))
        elif needs:
            p.italic(("Prerequisite:", ITALIC), needs)
        p.text(f"You have learned from the {p.w.thing()}. You gain the following benefits:")
        for title in ("Steady Hand", "Long Practice"):
            if new:
                p.run_in(title, p.w.rule())
            else:
                p.text("- " + p.w.rule())


def species_2014(p, name, subs, size=18):
    with p.entry("species", name):
        p.title(name, size)
        p.text(p.w.prose(3))
        p.title(f"{name} Traits", 13)
        p.text(f"Your {name.lower()} character has these traits. {p.w.line()}")
        for label, text in (("Ability Score Increase", "Your Constitution score increases by 2."), ("Age", p.w.line()), ("Alignment", p.w.line()),
                            ("Size", "Your size is Medium."), ("Speed", "Your base walking speed is 30 feet."), ("Kiln Skin", p.w.rule()), ("Languages", p.w.line())):
            p.run_in(label, text)
        for sub in subs:
            p.title(sub, 12)
            p.text(p.w.prose(1))
            p.run_in("Ability Score Increase", "Your Wisdom score increases by 1.")
            p.run_in("Old Habit", p.w.rule())


def species_2024(p, name, lineages, size=18):
    with p.entry("species", name):
        p.title(name, size)
        p.text(p.w.prose(3))
        p.title(f"{name} Traits", 13)
        p.field("Creature Type:", "Humanoid")
        p.field("Size:", "Medium or Small, chosen when you pick this species")
        p.field("Speed:", "30 feet")
        p.text(f"As a {name}, you have these special traits. {p.w.line()}")
        p.run_in("Marsh Lineage", p.w.rule())
        p.run_in("Lantern Sight", p.w.rule())
        p.title(f"{name} Lineages", 12)
        p.rows([("Lineage", "Level 1", "Level 3"), *lineages], (0, 80, 170))


def background_2014(p, name, size=18):
    with p.entry("background", name):
        p.title(name, size)
        p.text(p.w.prose(3))
        for label, text in (("Skill Proficiencies:", "History, Persuasion"), ("Tool Proficiencies:", "One set of tinker tools"),
                            ("Languages:", "One of your choice"), ("Equipment:", f"A {p.w.thing()}, a {p.w.thing()}, and a pouch with 15 gp")):
            p.field(label, text)
        p.title("Feature: Known at the Weir", 13)
        p.text(p.w.prose(3))
        p.title("Suggested Characteristics", 13)
        p.text(p.w.prose(1))
        p.rows([("d4", "Personality Trait"), *((str(i), f"I like the {p.w.thing()}.") for i in range(1, 5))], (0, 30))


def background_2024(p, name, size=18):
    with p.entry("background", name):
        p.title(name, size)
        for label, text in (("Ability Scores:", "Strength, Constitution, Wisdom"), ("Feat:", "Tough"), ("Skill Proficiencies:", "Athletics and Survival"),
                            ("Tool Proficiency:", "Cartographer's Tools"), ("Equipment:", f"Choose A or B: (A) {p.w.thing()}, {p.w.thing()}, 9 gp; or (B) 50 gp")):
            p.field(label, text)
        p.y -= 3
        p.text(p.w.prose(3))


def subclass(p, name, cls, titles, new=False, size=20, step=12, small=False, eyebrow=True, lede=2, mark=None):
    """mark: "text" says the level in the text, "line" on a line of its own, "head" in the title."""
    mark = mark or ("head" if new else "text")
    with p.entry("subclass", name, cls=cls, features=[t[:2] for t in titles]) as e:
        p.title(name, size, small=small)
        if eyebrow:
            p.italic(eyebrow if isinstance(eyebrow, str) else f"{cls.capitalize()} Subclass")
        p.text(p.w.prose(lede))
        for title, level in titles:
            p.title(title, step, label=f"Level {level}: " if mark == "head" else "", small=small)
            if mark == "line":
                p.italic((f"{nth(level)}-level {name} feature", ITALIC))
            p.text((f"At {nth(level)} level, you learn a new way. " if mark == "text" else "") + p.w.rule(), p.w.prose(2))
        e["pieces"] = [x for x in e["pieces"] if not x.endswith("Subclass")]


RANKS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


def _bonus(n):
    return f"{(n - 10) // 2:+d}".replace("-", "\u2212")


def monster(p, name, kind="Medium undead, neutral evil", ac=14, hp="45 (6d8 + 18)", cr="3", xp="700", scores=(16, 12, 16, 8, 13, 9), new=False, legendary=False, size=15):
    """Both ways of setting a stat block."""
    with p.entry("monster", name, numbers={"ac": ac, "hp": int(hp.split()[0]), "crText": cr, "scores": scores}):
        p.room(230)
        p.y -= 10
        p.title(name, size, font=BOLD)
        p.words([(kind, ITALIC)], size=8)
        p.y -= 5

        def line(label, text):
            p.words([(label, SANS_BOLD, LABEL), (text, SANS)], size=8.5)
        if new:
            p.y -= 11
            p.c.setFont(SANS_BOLD, 8.5)
            p.c.drawString(p.x, p.y, "AC")
            p.c.drawString(p.x + 90, p.y, "Initiative")
            p.c.setFont(SANS, 8.5)
            p.c.drawString(p.x + 18, p.y, str(ac))
            p.c.drawString(p.x + 136, p.y, "+1 (11)")
            p.note(str(ac))
            line("HP", hp)
            line("Speed", "30 ft., Swim 20 ft.")
            p.y -= 6
            p.y -= 9
            p.c.setFont(SANS, 6)
            for i in range(3):
                p.c.drawString(p.x + 42 + i * 76, p.y, "MOD")
                p.c.drawString(p.x + 60 + i * 76, p.y, "SAVE")
            for i, (rank, n) in enumerate(zip(RANKS, scores)):
                if i % 3 == 0:
                    p.y -= 11
                at = p.x + i % 3 * 76
                p.c.setFont(SANS_BOLD, 8.5)
                p.c.drawString(at, p.y, rank)
                p.c.setFont(SANS, 8.5)
                for x, text in ((24, str(n)), (42, _bonus(n)), (60, _bonus(n))):
                    p.c.drawString(at + x, p.y, text)
                p.note(str(n))
            p.y -= 6
        else:
            line("Armor Class", f"{ac} (natural armor)")
            line("Hit Points", hp)
            line("Speed", "30 ft., swim 20 ft.")
            p.y -= 6
            for text in (RANKS, [f"{n} ({_bonus(n)})" for n in scores]):
                p.y -= 11
                p.c.setFont(SANS_BOLD if text is RANKS else SANS, 8.5)
                for i, t in enumerate(text):
                    p.c.drawString(p.x + 4 + i * 37, p.y, t)
                    if text is not RANKS:
                        p.note(t)
            p.y -= 6
        line("Skills", "Stealth +5, Perception +3")
        line("Senses", "darkvision 60 ft., passive Perception 13")
        line("Languages", "Common, Primordial")
        line(*(("CR", f"{cr} (XP {xp}; PB +2)") if new else ("Challenge", f"{cr} ({xp} XP)")))
        p.y -= 6

        def head(text):
            p.y -= 4
            p.words([(text, BODY, LABEL)], size=12, keep=3)
            p.y -= 3
        if new:
            head("Traits")
        p.words([("Damp Step.", SANS_BOLD), (p.w.prose(1), SANS)], size=8.5)
        head("Actions")
        p.words([("Multiattack.", SANS_BOLD), ("The creature makes two attacks with its " + p.w.thing() + ".", SANS)], size=8.5)
        p.words([("Wet Fist.", SANS_BOLD), ("Melee Attack Roll: +5, reach 5 ft. Hit: 9 (1d12 + 3) Bludgeoning damage." if new else
                                            "Melee Weapon Attack: +5 to hit, reach 5 ft., one target. Hit: 9 (1d12 + 3) bludgeoning damage.", SANS)], size=8.5)
        head("Reactions")
        p.words([("Turn Aside.", SANS_BOLD), (p.w.prose(1), SANS)], size=8.5)
        if legendary:
            head("Legendary Actions")
            p.words([("The creature can take 3 legendary actions, one at a time and only at the end of the turn of another creature.", SANS)], size=8.5)
            p.words([("Slow Wave.", SANS_BOLD), (p.w.prose(1), SANS)], size=8.5)
        p.y -= 10


def pocket(p, new=False):
    """The same three things, for each way of setting a page."""
    subclass(p, "College of Rust" if not new else "Path of the Salt Road", "bard" if not new else "barbarian",
             [("Iron Verse", 3), ("Second Coat", 6), ("Last Filing", 14)] if not new else [("White Dust", 3), ("Long Walk", 6), ("Dry Wind", 10), ("Far Gate", 14)], new=new)
    p.title("Beasts of the Yard", 18)
    p.text(p.w.prose(3))
    monster(p, "Weir Hag", new=new)


# --------------------------------------------------------------------------
# the documents
# --------------------------------------------------------------------------

KINDS = {}


def kind(maker):
    def keep(make):
        KINDS[make.__name__] = make
        make.maker = maker
        return make
    return keep


@kind("two columns, boxes, a map page")
def adventure():
    p = Sheet(11, cols=2, size=9.5, footer="#", indent=8, title="The Bell Under the Weir")
    w = p.w
    p.title("The Bell Under the Weir", 34, wide=True)
    p.text(f"An adventure for four characters of 3rd to 5th level. {w.prose(1)}")

    def aloud(text):
        with p.entry("read", " ".join(text.split()[:4])):
            p.read_aloud(text)

    p.title("Adventure Background", 20)
    p.text(w.prose(4), w.prose(4))
    p.title("Adventure Hooks", 20)
    p.text("- " + w.prose(1), "- " + w.prose(1), w.prose(3))
    p.next_page()
    p.title("Part 1: The Dry Ferry", 24)
    p.text(w.prose(3))
    p.title("1. The Landing", 15)
    aloud(f"You see {w.r.choice(NOUNS)} smoke over the water, and nobody answers your call. {w.prose(2)}")
    p.text(w.prose(4), f"The characters can search the {w.thing()} with a DC 13 Wisdom (Perception) check. {w.prose(2)}")
    p.sidebar("If the Party Turns Back", [w.prose(2), w.prose(1)])
    p.title("2. The Bell Pit", 15)
    aloud(f"A stair goes down before you, and the walls sweat. {w.prose(2)}")
    p.text(w.prose(4), w.prose(3))
    p.title("Treasure", 12)
    p.text(w.prose(1))
    p.next_page()
    p.title("Part 2: Under the Weir", 24)
    p.text(w.prose(3))
    p.title("3. The Flooded Stair", 15)
    aloud(f"Cold air meets you at the last step. {w.prose(1)}")
    p.text(w.prose(3), w.prose(4))
    p.title("Rewards", 20)
    p.text(w.prose(1))
    item(p, "Clapper of the Drowned Bell", "Wondrous item", "rare (requires attunement)")
    p.next_page()
    p.title("Appendix: Creatures", 24)
    monster(p, "Bell Warden", legendary=True)
    monster(p, "Weir Eel", "Small beast, unaligned", 12, "9 (2d6 + 2)", "1/4", "50")
    p.next_page()
    with p.entry("map", "Map 1: The Weir"):
        p.title("Map 1: The Weir", 20)
    for i in range(14):
        p.c.circle(180 + 12 * i, 300, 40)
    return p.key(adventure="The Bell Under the Weir", say="adventure")


@kind("one page, a map and numbered rooms")
def one_page_dungeon():
    p = Sheet(12, cols=2, size=9)
    p.title("The Kiln Cellar", 26, wide=True)
    p.text(f"An adventure for four 2nd-level characters. {p.w.prose(2)}")
    p.picture(330, 420, 220, 250)
    for i, room in enumerate(("Ash Stair", "Cold Oven", "Potter's Bench", "Wet Clay Store"), 1):
        p.title(f"{i}. {room}", 12)
        p.text(p.w.prose(3))
    return p.key(adventure="The Kiln Cellar", say="adventure")


@kind("two columns, 2014 stat blocks")
def monsters_2014():
    p = Sheet(13, cols=2, size=9.5, footer="THE YARD BOOK | #")
    p.title("Things of the Yard", 28, wide=True)
    for i, (name, *more) in enumerate((("Kettle Wight",), ("Thatch Drake", "Large dragon, chaotic neutral", 16, "102 (12d10 + 36)", "6", "2,300", (19, 14, 17, 11, 15, 12)),
                                       ("Gutter Imp", "Tiny fiend (devil), lawful evil", 13, "7 (3d4)", "1/2", "100", (6, 17, 10, 12, 11, 14)))):
        p.title(f"The {name.split()[0]} Kin", 18)
        p.text(p.w.prose(4), p.w.prose(3))
        monster(p, name, *more, legendary=i == 1)
    return p.key(say="3 monsters")


@kind("two columns, 2024 stat blocks")
def monsters_2024():
    p = Sheet(14, cols=2, size=9.5)
    for name, *more in (("Chimney Ghast", "Medium Undead, Neutral Evil"), ("Sluice Ogre", "Large Giant, Chaotic Evil", 13, "95 (10d10 + 40)", "5", "1,800", (21, 8, 18, 6, 9, 7))):
        p.title(name + "s", 18)
        p.text(p.w.prose(4), p.w.prose(3))
        monster(p, name, *more, new=True)
    return p.key(say="2 monsters")


@kind("two columns, one spell over a page break")
def spells_2014():
    p = Sheet(15, cols=2, size=9.5, hyphens=True)
    p.title("A Book of Small Fires", 26, wide=True)
    p.title("Spell Descriptions", 18)
    p.text(p.w.prose(2))
    for name, level, school, *more in (("Ashen Whisper", 0, "Evocation"), ("Bramble Ladder", 2, "conjuration"), ("Cinder Veil", 1, "illusion", "1 bonus action"),
                                       ("Kettle's Scream", 3, "evocation (ritual)"), ("Lock the Orchard", 5, "abjuration", "1 minute", "Touch"),
                                       ("Slow Harvest", 4, "necromancy"), ("Tide of Pebbles", 6, "transmutation"), ("Unmake the Hinge", 7, "transmutation")):
        spell(p, name, level, school, *more, more=2)
    return p.key(say="8 spells")


@kind("two columns, 2024 wording")
def spells_2024():
    p = Sheet(16, cols=2, size=9.5)
    for name, level, school, time in (("Amber Snare", 1, "Conjuration", "Bonus Action"), ("Gutter Song", 0, "Enchantment", "Action"), ("Ivory Weir", 4, "Abjuration", "Action or Ritual"),
                                      ("Rookery Flight", 3, "Transmutation", "Reaction, which you take when you fall")):
        spell(p, name, level, school, time, new="Sorcerer, Wizard")
    return p.key(say="4 spells")


@kind("cards, nine to a page")
def spell_cards():
    p = Sheet(17, cols=3, size=7, edge=24, gutter=18)
    for i, name in enumerate(("Bent Nail", "Cold Lamp", "Dry Well", "Even Keel", "Far Bell", "Good Rope", "High Tide", "Iron Moth", "Jar of Rain")):
        spell(p, name, 1 + i % 3, "evocation", size=9)
        p.y = p.top - (i % 3 + 1) * 240
        if i % 3 == 2:
            p.next_col()
    return p.key(say="9 spells")


@kind("two columns, a table in one item")
def magic_items():
    p = Sheet(18, cols=2, size=9.5)
    p.title("Things Worth Keeping", 26, wide=True)
    item(p, "Cloak of the Quiet Gate", "Wondrous item", "uncommon (requires attunement)")
    item(p, "Ferryman's Oar", "Weapon (quarterstaff)", "very rare (requires attunement by a druid)")
    item(p, "Inkwell of Second Thoughts", "Wondrous item", "common", [("d4", "What it writes"), *((str(i), f"The {p.w.thing()}") for i in range(1, 5))])
    item(p, "Potion of Cellar Air", "Potion", "rarity varies")
    item(p, "Vane of the North", "Staff", "legendary (requires attunement by a sorcerer, warlock, or wizard)")
    return p.key(say="5 magic items")


@kind("two columns, some with no prerequisite")
def feats_2014():
    p = Sheet(19, cols=2, size=9.5)
    p.title("New Feats", 26, wide=True)
    p.text(p.w.prose(2))
    for name, needs in (("Bellows Lungs", None), ("Hinge Breaker", "Strength 13 or higher"), ("Lamp Sworn", "The ability to cast at least one spell"), ("Quick Thatcher", None)):
        feat(p, name, needs)
    return p.key(say="4 feats")


@kind("two columns, 2024 wording")
def feats_2024():
    p = Sheet(20, cols=2, size=9.5)
    for name, new, needs in (("Barrel Born", "Origin Feat", None), ("Parapet Fighter", "General Feat", "Level 4+, Strength or Dexterity 13+"), ("Boon of the Weir", "Epic Boon Feat", "Level 19+")):
        feat(p, name, needs, new)
    return p.key(say="3 feats")


@kind("two columns, 2014, with subraces")
def species_with_subraces():
    p = Sheet(21, cols=2, size=9.5)
    species_2014(p, "Kilnborn", ("Ash Kilnborn", "Glaze Kilnborn"))
    return p.key(say="species")


@kind("two columns, 2024, with a table of lineages")
def species_with_lineages():
    p = Sheet(22, cols=2, size=9.5)
    species_2024(p, "Mirefolk", (("Reed", "Druidcraft", "Entangle"), ("Peat", "Light", "Fog Cloud"), ("Heron", "Guidance", "Jump")))
    species_2024(p, "Oxenkin", (("Plough", "Mending", "Shield"), ("Yoke", "Friends", "Heroism")))
    return p.key(say="2 species")


@kind("two columns, 2014")
def backgrounds_2014():
    p = Sheet(23, cols=2, size=9.5)
    background_2014(p, "Lock Keeper")
    background_2014(p, "Bell Founder")
    return p.key(say="2 backgrounds")


@kind("two columns, 2024")
def backgrounds_2024():
    p = Sheet(24, cols=2, size=9.5)
    for name in ("Weir Warden", "Tallow Maker", "Road Mender"):
        background_2024(p, name)
    return p.key(say="3 backgrounds")


def whole_class(p, name, new, lore=1):
    feats = [(1, "Lamp Oil"), (1, "Steady Flame"), (2, "Wick and Snuffer"), (5, "Bright Hour"), (9, "Carry the Dark"), (14, "Unspilled"), (20, "Last Light")]
    with p.entry("class", name, features=[(t, n) for n, t in feats]):
        p.title(name, 26)
        p.text(*(p.w.prose(4) for _ in range(lore)))
        p.title(f"The {name}" if not new else f"{name} Features", 14)
        by = {n: ", ".join(t for m, t in feats if m == n) for n in range(1, 21)}
        by.update({3: f"{name} Subclass", 4: "Ability Score Improvement"})
        p.rows([("Level", "Bonus", "Features", "Oil"), *((str(n) if new else nth(n), f"+{2 + (n - 1) // 4}", by[n] or "\u2014", str(2 + n // 3)) for n in range(1, 21))],
               (0, 36, 72, 215), over_pages=True)
        if new:
            p.rows([("Core Traits", ""), ("Primary Ability", "Wisdom"), ("Hit Point Die", "D8 per level"), ("Saving Throws", "Wisdom and Charisma"),
                    ("Weapon Training", "Simple weapons"), ("Armor Training", "Light armor")], (0, 110))
        else:
            p.title("Class Features", 16)
            p.text(f"As a {name.lower()}, you gain the following class features.")
            p.title("Hit Points", 12)
            p.field("Hit Dice:", f"1d8 per {name.lower()} level")
            p.field("Hit Points at 1st Level:", "8 + your Constitution modifier")
            p.title("Proficiencies", 12)
            p.field("Armor:", "Light armor")
            p.field("Weapons:", "Simple weapons")
            p.field("Saving Throws:", "Wisdom, Charisma")
        for n, t in feats:
            p.title(t, 12, label=f"Level {n}: " if new else "")
            p.text((f"Starting at {nth(n)} level, you learn a new way. " if not new and n > 1 else "") + p.w.rule(), p.w.prose(2))


@kind("two columns, 2014, table over a page break")
def class_2014():
    p = Sheet(25, cols=2, size=9.5, hyphens=True)
    whole_class(p, "Lamplighter", False, lore=16)
    p.title("Lamplighter Orders", 20)
    p.text(p.w.prose(2))
    subclass(p, "Order of the Brass Wick", "lamplighter", [("Warm Hands", 3), ("Snuff", 7), ("Second Lamp", 15)], size=16, eyebrow=False)
    subclass(p, "Order of the Green Flame", "lamplighter", [("Odd Colour", 3), ("Marsh Light", 7), ("False Dawn", 15)], size=16, eyebrow=False)
    return p.key(say="class")


@kind("two columns, 2024")
def class_2024():
    p = Sheet(26, cols=2, size=9.5)
    whole_class(p, "Bellringer", True)
    subclass(p, "Ringer of Low Notes", "bellringer", [("Under Hum", 3), ("Ground Bell", 6), ("Shake Loose", 10)], new=True, size=18, eyebrow="Bellringer Subclass")
    return p.key(say="class")


@kind("two columns, a class, items and creatures in one book")
def rulebook():
    """A book of rules for all: what follows the classes counts as much as they do."""
    p = Sheet(31, cols=2, size=9.5)
    p.title("Classes", 30)
    whole_class(p, "Lamplighter", False)
    for name in ("Order of the Brass Wick", "Order of the Green Flame"):
        subclass(p, name, "lamplighter", [("Warm Hands", 3), ("Snuff", 7), ("Second Lamp", 15)], size=16, eyebrow=False)
    p.next_page()
    p.title("Magic Items", 30)
    item(p, "Thimble of Mending", "Wondrous item", "uncommon (requires attunement)")
    p.next_page()
    p.title("Monsters", 30)
    monster(p, "Chimney Ghast", "Medium Undead, Neutral Evil", new=True)
    monster(p, "Sluice Ogre", "Large Giant, Chaotic Evil", 13, "95 (10d10 + 40)", "5", "1,800", (21, 8, 18, 6, 9, 7), new=True)
    return p.key(say="2 monsters")


@kind('two columns, "Level 3:" in the titles')
def subclasses_2024():
    p = Sheet(27, cols=2, size=9.5)
    subclass(p, "Circle of the Hedgerow", "druid", [("Bramble Spells", 3), ("Nest", 6), ("Thorn Coat", 10), ("Old Growth", 14)], new=True)
    subclass(p, "Slate Reader", "wizard", [("Chalk Savant", 3), ("Wipe Clean", 6), ("Hard Copy", 10), ("Final Mark", 14)], new=True)
    return p.key(say="2 subclasses")


@kind('one column, "At 3rd level" in the text')
def subclasses_2014():
    p = Sheet(28, size=11, edge=72)
    subclass(p, "Oath of the Ferry", "paladin", [("Toll", 3), ("Aura of Still Water", 7), ("Far Bank", 15), ("Last Crossing", 20)], eyebrow="Sacred Oath")
    subclass(p, "Cooper", "rogue", [("Barrel Sense", 3), ("Loose Stave", 9), ("Rolling Start", 13), ("Watertight", 17)], eyebrow="Roguish Archetype")
    return p.key(say="2 subclasses")


def mixed(p):
    p.title("Playtest of the Yard", 26, wide=True)
    p.text(p.w.prose(3))
    p.title("Subclasses", 22)
    subclass(p, "Conclave of the Hedge", "ranger", [("Hedge Magic", 3), ("Low Door", 7), ("Quick Thorn", 11), ("Whole Field", 15)], mark="line", size=17)
    p.title("Spells", 22)
    spell(p, "Cobble Step", 1, "transmutation")
    spell(p, "Hush the Mill", 3, "illusion")
    p.title("Feats", 22)
    feat(p, "Weir Runner", "Dexterity 13 or higher")
    p.title("Magic Items", 22)
    item(p, "Thimble of Mending", "Wondrous item", "uncommon")
    p.title("Species", 22)
    species_2014(p, "Dovefolk", ("Loft Dovefolk",), size=17)
    p.title("Creatures", 22)
    monster(p, "Yard Golem", "Large construct, unaligned", 17, "85 (9d10 + 36)", "5", "1,800", (20, 7, 18, 3, 10, 2))


@kind("two columns, all kinds in one")
def mixed_playtest():
    p = Sheet(29, cols=2, size=9.5, footer="#", hyphens=True)
    mixed(p)
    return p.key(say="subclass")


@kind("two columns, weapons and prices")
def gear_list():
    p = Sheet(30, size=11, edge=72)
    p.title("Tools of the Trade", 22)
    p.text(p.w.prose(3))
    with p.entry("equipment", None):
        p.rows([("Weapon", "Cost", "Damage", "Weight", "Properties"), ("Boat hook", "2 gp", "1d8 piercing", "4 lb.", "Reach, two-handed"),
                ("Cobbler's knife", "5 sp", "1d4 slashing", "1/2 lb.", "Finesse, light"), ("Flail of links", "12 gp", "1d8 bludgeoning", "3 lb.", "Versatile (1d10)")],
               (0, 110, 160, 260, 320))
    p.text(p.w.prose(3))
    return p.key(say="gear|equipment")


# -- how a page is laid out ---------------------------------------------------


@kind("one column")
def columns_1():
    p = Sheet(40, size=11, edge=72)
    pocket(p)
    return p.key(say="1 subclass")


@kind("two columns")
def columns_2():
    p = Sheet(41, cols=2, size=9.5)
    pocket(p)
    return p.key(say="1 subclass")


@kind("three columns, landscape")
def columns_3():
    p = Sheet(42, cols=3, size=9, page=(842, 595), edge=36)
    pocket(p)
    return p.key(say="1 subclass")


@kind("three narrow columns, upright")
def columns_3_upright():
    p = Sheet(43, cols=3, size=8, edge=36, gutter=16)
    pocket(p)
    return p.key(say="1 subclass")


@kind("one wide box over two columns")
def sidebar_across():
    p = Sheet(44, cols=2, size=9.5)
    subclass(p, "College of Rust", "bard", [("Iron Verse", 3), ("Second Coat", 6), ("Last Filing", 14)])
    p.next_page()
    p.width, p.cols, was = 612 - 108, 1, (p.width, p.cols)
    p.sidebar("On the Care of Iron", [p.w.prose(4), p.w.prose(5)])
    p.width, p.cols = was
    p.top = p.y                                # both columns begin under the box
    p.title("The Yard After Dark", 14)
    p.text(*(p.w.prose(4) for _ in range(12)))
    return p.key(say="1 subclass")


@kind("one column, a table of 40 rows")
def table_over_pages():
    p = Sheet(46, size=11, edge=72, footer="#")
    p.title("Odds of the Road", 20)
    p.text(*(p.w.prose(5) for _ in range(5)))
    p.rows([("d40", "What you meet", "Where"), *((str(i), f"A {p.w.thing()}", f"by the {p.w.thing()}") for i in range(1, 41))], (0, 60, 250), over_pages=True)
    p.text(p.w.prose(3))
    return p.key(tables=[41])


@kind("the page turned by a note in the file")
def turned_pages():
    p = Sheet(47, cols=2, size=9.5, page=(792, 612))
    pocket(p)
    got = p.key(say="1 subclass")
    return {**got, "data": turned(got["data"], 90)}


@kind("a table printed on its side")
def sideways_table():
    p = Sheet(48, cols=2, size=9.5)
    pocket(p)
    p.next_page()
    p.c.saveState()
    p.c.translate(560, 60)
    p.c.rotate(90)
    p.c.setFont(BODY, 10)
    for i in range(18):
        for x in (0, 220, 440):
            text = p.w.thing()
            p.plain(x, 20 * i, text)
            p.note(text)
    p.c.restoreState()
    return p.key(say="1 subclass")


@kind("two pages side by side on one")
def spread():
    p = Sheet(49, cols=4, size=9.5, page=(1224, 792), gutter=30)
    pocket(p)
    return p.key(say="1 subclass")


# -- how programs set type ----------------------------------------------------

PLAIN_BODY = {BODY: ("BAAAAA+BookInsanityRemake", {}), TITLE: ("CAAAAA+MrEavesRemake", {})}


@kind("Homebrewery: a web page printed")
def by_homebrewery():
    p = Sheet(60, cols=2, size=9, hyphens=True, footer="PART 1 | THE YARD     #", producer="Skia/PDF m118", creator="Chromium")
    p.fonts = {BODY: ("BAAAAA+BookInsanityRemake", {}), TITLE: ("CAAAAA+MrEavesRemake", {}), SANS: ("DAAAAA+ScalySansRemake", {})}
    with p.entry("subclass", "Warden of Cinders", cls="ranger", features=[("Cinder Mark", 3), ("Smoke Walk", 7), ("Rekindle", 11)]) as e:
        p.title("Warden of Cinders", 22)
        p.italic("Ranger Conclave")
        e["pieces"].clear()
        drop_cap(p, p.w.prose(4))
        for t, n in e["features"]:
            p.title(t, 12)
            p.italic((f"{nth(n)}-level Warden of Cinders feature", ITALIC))
            p.text(p.w.rule(), p.w.prose(2))
    p.sidebar("Note for the Table", [p.w.prose(2)])
    monster(p, "Weir Hag")
    return p.key(say="1 subclass")


@kind("GM Binder: titles with a shadow")
def by_gm_binder():
    p = Sheet(61, cols=2, size=9, hyphens=True, shadow=True, producer="Skia/PDF m90", creator="HeadlessChrome")
    p.fonts = PLAIN_BODY
    pocket(p)
    return p.key(say="1 subclass")


@kind("Word: one column, small headings, Symbol dots")
def by_word():
    p = Sheet(62, size=11, edge=72, font=SANS, producer="Microsoft\u00ae Word for Microsoft 365")
    subclass(p, "College of Rust", "bard", [("Iron Verse", 3), ("Second Coat", 6), ("Last Filing", 14)], size=16, step=13)
    p.text("- " + p.w.prose(1), "- " + p.w.prose(1), "- " + p.w.prose(1))
    p.rows([("Bard Level", "Spells"), ("3rd", "Shield, Heroism"), ("5th", "Heat Metal, Shatter")], (0, 90))
    p.fonts = {SANS: ("BAAAAA+Calibri", {"\u2022": "\uf0b7"}), TITLE: ("CAAAAA+Calibri-Light", {})}
    return p.key(say="1 subclass")


@kind("InDesign: no spaces, ligatures, soft hyphens")
def by_indesign():
    p = Sheet(63, cols=2, size=9.5, hyphens=True, soft=True, ligatures=True, indent=9, producer="Adobe PDF Library 15.0", creator="Adobe InDesign 16.1")
    p.fonts = {f: (n, {"\u00ae": "\ufb01", "\u00a9": "\ufb02", "\u00ad": "\u00ad"}) for f, n in
               ((BODY, "BAAAAA+Bembo"), (TITLE, "CAAAAA+ModestoCaps"), (BOLD, "DAAAAA+Bembo-Bold"), (SANS, "EAAAAA+ScalaSans"))}
    pocket(p)
    return p.key(say="1 subclass")


@kind("titles in private codes (U+F041 for A)")
def private_codes():
    p = Sheet(64, cols=2, size=9.5)
    pocket(p)
    p.fonts = {TITLE: ("CAAAAA+NodestoCaps", private())}
    return p.key(say="1 subclass")


@kind("titles in small capitals of two sizes")
def small_caps():
    p = Sheet(65, cols=2, size=9.5)
    subclass(p, "College of Rust", "bard", [("Iron Verse", 3), ("Second Coat", 6), ("Last Filing", 14)], small=True)
    return p.key(say="1 subclass")


def drop_cap(p, text):
    """A great first letter beside three lines."""
    from tests.pdfs import stringWidth as wide                                       # noqa: PLC0415
    p.note(text)
    p.room(60)
    w = wide(text[0], BOLD, 34) + 2
    p.c.setFont(BOLD, 34)
    p.c.drawString(p.x, p.y - 28, text[0])
    rest = text[1:].split(" ")
    for i in range(20):
        if not rest:
            break
        left, line = p.width - (w if i < 3 else 0), []
        while rest and wide(" ".join([*line, rest[0]]), p.font, p.size) < left:
            line.append(rest.pop(0))
        p.room(p.size * 1.2)
        p.y -= p.size * 1.2
        p.c.setFont(p.font, p.size)
        p.c.drawString(p.x + (w if i < 3 else 0), p.y, " ".join(line))
    p.y -= 4


@kind("a great first letter in each part")
def drop_caps():
    p = Sheet(66, cols=2, size=9.5)
    p.title("The Yard and Its People", 24, wide=True)
    for t in ("The Gate", "The Well", "The Loft"):
        p.title(t, 16)
        drop_cap(p, p.w.prose(5))
        p.text(p.w.prose(4), p.w.prose(3))
    return p.key()


@kind("no letter for the space")
def no_spaces():
    p = Sheet(67, cols=2, size=9.5, spaceless=True)
    pocket(p)
    return p.key(say="1 subclass")


# -- what is hard or impossible to read ---------------------------------------


@kind("a scan with a program's reading behind it")
def scan_with_text():
    p = Sheet(70, cols=2, size=10, jitter=True, producer="ABBYY FineReader 15")
    furnish = p.furnish

    def paper():
        p.c.drawImage(_picture((40, 50)), 0, 0, 612, 792)
        furnish()
    p.furnish = paper
    paper()
    subclass(p, "College of Rust", "bard", [("Iron Verse", 3), ("Second Coat", 6), ("Last Filing", 14)])
    return p.key(say="scanned")


@kind("a scan, only pictures")
def scan_bare():
    p = Sheet(71)
    for i in range(3):
        p.picture(0, 0, 612, 792)
        if i < 2:
            p.c.showPage()
    return p.key(why="scan", say="picture")


@kind("two pages with text and one picture")
def scan_in_part():
    p = Sheet(72, size=11, edge=72)
    subclass(p, "College of Rust", "bard", [("Iron Verse", 3), ("Second Coat", 6), ("Last Filing", 14)])
    p.next_page()
    p.picture(0, 0, 612, 792)
    return p.key(say="1 page is only pictures")


@kind("a password")
def locked():
    from reportlab.lib.pdfencrypt import StandardEncryption                          # noqa: PLC0415
    p = Sheet(73, password=StandardEncryption("secret", ownerPassword="other"))
    p.text("Nobody may read this.")
    p.pieces.clear()
    return p.key(why="locked", say="password")


@kind("damaged: the end of the file is gone")
def cut_short():
    p = Sheet(74, cols=2, size=9.5)
    for _ in range(3):
        p.title("Page of the Yard", 16)
        p.text(*(p.w.prose(5) for _ in range(6)))
        p.next_page()
    data = p.done()
    return {"data": data[:len(data) * 55 // 100], "pieces": [], "want": {}, "why": "broken", "say": "damaged"}


@kind("damaged: no PDF after its first line")
def rubbish():
    return {"data": b"%PDF-1.7\n" + zlib.compress(b"nothing of use " * 200), "pieces": [], "want": {}, "why": "broken", "say": "damaged"}


# -- what holds nothing for the library ---------------------------------------


@kind("a form with its boxes filled in")
def character_sheet():
    p = Sheet(80, size=9)
    form = p.c.acroForm
    p.title("Character Sheet", 18)
    y = 690
    for i, (label, value) in enumerate((("Character Name", "Tessaly Marrow"), ("Class & Level", "Fighter 5"), ("Background", "Lock Keeper"), ("Species", "Human"),
                                        ("Strength", "16"), ("Dexterity", "12"), ("Armor Class", "17"), ("Hit Point Maximum", "44"), ("Proficiency Bonus", "+3"),
                                        ("Features & Traits", "Second Wind and a crooked kettle"), ("Equipment", "Rope with nine knots"))):
        x, at = 54 + 260 * (i % 2), y - 44 * (i // 2)
        p.c.setFont(SANS, 7)
        p.c.drawString(x, at - 10, label)
        p.note(label)
        form.textfield(name=f"f{i}", value=value, x=x, y=at, width=240, height=18, fontSize=10, borderWidth=0)
        p.note(value)
    return p.key(why=True, say="character sheet")


@kind("one column, house rules and tables")
def rules_only():
    p = Sheet(81, size=11, edge=72)
    p.title("House Rules for Long Roads", 24)
    p.text(p.w.prose(3))
    for t in ("Weather", "Getting Lost", "Broken Wheels"):
        p.title(t, 15)
        p.text(f"Each character makes a DC 12 Constitution saving throw. A character of 5th level or higher has advantage. {p.w.prose(2)}", p.w.prose(3))
        p.rows([("d6", "What happens"), *((str(i), f"The {p.w.thing()} breaks") for i in range(1, 7))], (0, 40))
    return p.key()


@kind("two columns, places and people")
def setting_only():
    p = Sheet(82, cols=2, size=9.5, footer="#")
    p.title("The Vale of Nine Weirs", 30, wide=True)
    p.text(p.w.prose(4))
    for t in ("Upper Vale", "Lower Vale", "The Salt Road"):
        p.title(t, 20)
        p.text(p.w.prose(4), p.w.prose(4))
        for u in ("People", "Trade", "Rumours"):
            p.title(u, 13)
            p.text(p.w.prose(4))
    return p.key()


@kind("a letter, no title at all")
def handout():
    p = Sheet(83, size=13, edge=90, font=ITALIC)
    p.text("Dear reeve,", p.w.prose(3), p.w.prose(3), "Yours in haste,", "The miller")
    return p.key(why=True)


@kind("a lease, nothing of D&D")
def not_dnd():
    p = Sheet(84, size=11, edge=72)
    p.title("Lease of a Workshop", 18)
    for i, t in enumerate(("Parties", "Term", "Rent", "Repairs", "Ending the Lease"), 1):
        p.title(f"{i}. {t}", 13)
        p.text(f"The tenant pays 40 a month for the shop on the second level. {p.w.prose(3)}")
    return p.key(why=True)


@kind("German")
def other_language():
    p = Sheet(85, cols=2, size=9.5)
    p.title("Pfad des Rostigen Nagels", 20)
    p.italic("Barbaren-Unterklasse")
    r = random.Random(85)
    nouns, verbs = "Amboss Kessel Garten Hammer Leuchter Brunnen Pfeiler Trichter".split(), "h\u00e4lt findet w\u00e4rmt \u00f6ffnet tr\u00e4gt st\u00f6\u00dft".split()

    def prosa(n):
        return " ".join(f"Der alte {r.choice(nouns)} {r.choice(verbs)} den gro\u00dfen {r.choice(nouns)} \u00fcber dem {r.choice(nouns)} und {r.choice(verbs)} ihn." for _ in range(n))
    p.text(prosa(3))
    for t, n in (("Rostige Haut", 3), ("Alter Zorn", 6), ("Letzter Schlag", 14)):
        p.title(t, 12)
        p.text(f"Ab der {n}. Stufe nimmst du weniger Schaden. {prosa(3)}", prosa(3))
    return p.key(say="(?i)language|English")


@kind("120 pages, all kinds")
def very_long():
    p = Sheet(90, cols=2, size=9.5, footer="#", header="The Great Book of the Yard", hyphens=True)
    things = [lambda i: spell(p, f"{ADJECTIVES[i].capitalize()} Hand", 1 + i % 5, "evocation"),
              lambda i: monster(p, f"{ADJECTIVES[i].capitalize()} Hound", "Medium beast, unaligned", 11 + i % 5),
              lambda i: item(p, f"{ADJECTIVES[i].capitalize()} Ring", "Ring", "rare (requires attunement)"),
              lambda i: subclass(p, f"College of the {NOUNS[i].capitalize()}", "bard", [("First Note", 3), ("Long Rest Note", 6), ("Closing Note", 14)])]
    i = 0
    while p.number < 120:
        p.title(f"Chapter {i + 1}: The {ADJECTIVES[-1 - i].capitalize()} Road", 24, wide=True)
        for t in ("Roads", "Inns", "Tolls"):
            p.title(t, 15)
            p.text(*(p.w.prose(5) for _ in range(9)))
        things[i % 4](i)
        i += 1
        p.next_page()
    return p.key(say="subclass")


# --------------------------------------------------------------------------
# reading one, and holding it against its key
# --------------------------------------------------------------------------

# How the reader's files are called here. The last two are the "not recognised" list.
FILES = {"subclasses": "subclass", "monster": "monster", "magic_item": "magic_item", "spell": "spell", "feat": "feat", "species": "species",
         "background": "background", "backgrounds": "background", "class": "class", "equipment": "equipment"}
OURS = {"id", "evidence", "confidence", "page", "pages", "order", "chars", "source", "extractionWarning", "fidelity", "adapter", "nameSource", "classSource",
        "mappingStatus", "parent", "depth", "stitched"}


def tokens(text):
    """Words, whatever way they are written: no case, no hyphen, "fi" as two letters."""
    import unicodedata                                                              # noqa: PLC0415
    text = unicodedata.normalize("NFKC", text).lower().replace("\u2019", "").replace("'", "").replace("\u00ad", "")
    return re.findall(r"\w+", re.sub(r"(?<=\w)[-\u2010-\u2015](?=\w)", "", text))


def strings(x):
    """All that a file says of the page, without what the reader says of itself."""
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in OURS:
                yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)
    elif isinstance(x, (str, int, float)) and not isinstance(x, bool):
        yield str(x)


class Told:
    """Words in their order, to be looked up by threes."""

    def __init__(self, texts):
        self.one, self.two, self.three = set(), set(), set()
        for t in texts:
            w = tokens(t)
            self.one.update(w)
            self.two.update(zip(w, w[1:]))
            self.three.update(zip(w, w[1:], w[2:]))

    def missing(self, pieces):
        """(words, words that are nowhere, places where the order is broken)"""
        total, gone, broken = 0, [], 0
        for piece in pieces:
            w = tokens(piece)
            total += len(w)
            if len(w) < 3:
                ok = not w or (w[0] in self.one if len(w) == 1 else tuple(w) in self.two)
                if not ok:
                    gone += w
                continue
            hit = [t in self.three for t in zip(w, w[1:], w[2:])]
            broken += hit.count(False)
            # A word is there when it stands beside the words it was printed beside.
            gone += [x for i, x in enumerate(w) if not any(hit[max(0, i - 2):i + 1])]
        return total, gone, broken


def flat(name):
    return " ".join(tokens(name or ""))


def read(key, split_pdf, shelf, folder):
    """Everything the reader makes of one PDF: {files, report, say, why}."""
    import json                                                                     # noqa: PLC0415
    pdf, out = folder / "book.pdf", folder / "out"
    pdf.write_bytes(key["data"])
    try:
        report = split_pdf.split(pdf, out)
    except Exception as exc:                                                        # noqa: BLE001
        say, why = shelf.why_unread(exc)
        return {"files": {}, "report": {}, "say": say, "why": why}
    files = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in out.glob("*.json") if not p.name.startswith("_")}
    return {"files": files, "report": report, "say": report["say"], "why": report["why"]}


def found(got):
    """{kind: [(name, class, entry)]}"""
    out = {}
    for stem, items in got["files"].items():
        if stem in FILES:
            out[FILES[stem]] = [(x.get("name") or x.get("title") or "", x.get("class"), x) for x in items]
    book = got["report"].get("adventure") or {}
    if book:
        out["map"] = [(m["title"], None, m) for m in book["maps"]]
        out["read"] = [(" ".join(p["text"].split()[:4]), None, p) for s in got["files"].get("sections", []) for p in s["parts"] if p["kind"] == "read"]
    return {k: v for k, v in out.items() if v}


CHECKS = ("finds", "whole", "kept", "order", "says")


def _finds(key, got):
    wrong, have, want = [], found(got), key["want"]
    for k in sorted({*have, *want}):
        mine, theirs = Counter(flat(e["name"]) for e in want.get(k, [])), Counter(flat(n) for n, _, _ in have.get(k, []))
        if k == "equipment" and mine and theirs:             # one table is enough
            continue
        if k == "read" and "adventure" not in key:
            continue
        lost, extra = mine - theirs, theirs - mine
        if lost:
            wrong.append(f"no {k} {', '.join(sorted(lost.elements())) or 'at all'}")
        if extra:
            wrong.append(f"{sum(extra.values())} false {k}: {', '.join(n[:40] or '(no name)' for n in sorted(extra)[:4])}")
        if k == "subclass":
            cls = {flat(n): c for n, c, _ in have.get(k, [])}
            wrong += [f"{e['name']} is a {cls[flat(e['name'])]}, not a {e['cls']}" for e in want.get(k, []) if flat(e["name"]) in cls and cls[flat(e["name"])] != e["cls"]]
    book = (got["report"].get("adventure") or {}).get("title")
    if flat(book) != flat(key.get("adventure")):
        wrong.append(f"adventure {book!r}, not {key.get('adventure')!r}")
    return wrong


def _whole(key, got):
    """Each find that has its name also has all of its text, and nothing of the next one's."""
    wrong, have = [], found(got)
    every = [(k, e) for k, es in key["want"].items() for e in es]
    for k, e in every:
        entry = next((x for n, _, x in have.get(k, []) if flat(n) == flat(e["name"])), None)
        if entry is None or e["name"] is None:
            continue
        told, own = Told(strings(entry)), Told(e["pieces"])
        total, gone, _ = told.missing(e["pieces"])
        if len(gone) > 0.02 * total:
            wrong.append(f"{e['name']} lacks {len(gone)} of its {total} words")
        for k2, other in every:
            if other is not e and k2 != "class" and other["pieces"]:
                theirs = [t for t in other["pieces"] if len(tokens(t)) > 9]
                n, not_here, _ = told.missing(theirs)
                # Two made spells share half of their sentences: only words that are the other's alone tell.
                if n and len(not_here) < 0.5 * n and len(not_here) < 0.5 * len(own.missing(theirs)[1]):
                    wrong.append(f"{e['name']} holds {other['name']} too")
        if e.get("features") and "features" not in entry:         # a class kept as one text: the titles are in it
            absent = [n for n, _ in e["features"] if told.missing([n])[1]]
            if absent:
                wrong.append(f"{e['name']}: no word of {', '.join(absent)}")
        elif e.get("features"):
            theirs = [(flat(f["name"]), f["level"]) for f in entry.get("features", [])]
            mine = [(flat(n), lv) for n, lv in e["features"]]
            if theirs != mine:
                wrong.append(f"{e['name']}: features {[f for f in mine if f not in theirs]} missing, {[f for f in theirs if f not in mine]} added")
        if e.get("numbers"):
            r, w = entry.get("record") or {}, e["numbers"]
            theirs = {n: r.get(n) for n in ("ac", "hp", "crText")}
            if theirs != {n: w[n] for n in theirs} or [r["abilities"].get(a.lower(), {}).get("score") for a in RANKS] != list(w["scores"]):
                wrong.append(f"{e['name']}: numbers {theirs}")
    for rows in key.get("tables", []):
        text = max((t.count("\n|") for f in got["files"].values() for t in strings(f)), default=0)
        if text < rows:
            wrong.append(f"a table of {rows} rows came out as {text}")
    return wrong


def held(key, got):
    """(words printed, words lost, places out of order)"""
    book = got["report"].get("adventure") or {}
    return Told([t for f in got["files"].values() for t in strings(f)] + [book.get("title") or "", book.get("lede") or ""]).missing(key["pieces"])


def judge(key, got):
    """{check: what is wrong, or ""} and the counts of words."""
    total, gone, broken = held(key, got)
    unread = not got["files"]
    why = key.get("why")
    says = []
    if (why is True and not got["why"]) or (isinstance(why, str) and got["why"] != why) or (not why and key["want"] and got["why"]):
        says.append(f"why is {got['why']!r}")
    if key.get("say") and not re.search(key["say"], got["say"]):
        says.append(f"does not say {key['say']!r}: {got['say'][:110]!r}")
    if unread and not got["why"]:
        says.append("nothing came out, and no reason is given")
    if gone and len(gone) > 0.5 * total and not got["why"]:
        says.append("most of it is lost, and nothing says so")
    return {"finds": "; ".join(_finds(key, got)), "whole": "; ".join(_whole(key, got)),
            "kept": f"{len(gone)} of {total} words are nowhere: {' '.join(gone[:12])}" if gone else "",
            "order": f"{broken} places out of order in {total} words" if broken - len(gone) > max(2, 0.02 * total) else "",
            "says": "; ".join(says)}, (total, len(gone), broken)


def row(name, verdict, counts, seconds=None):
    """One line of the table."""
    total, gone, broken = counts
    marks = "  ".join(f"{'ok' if not verdict[c] else 'NO':<5}" for c in CHECKS)
    kept = "    -" if not total else f"{100 * (total - gone) / total:5.1f}"
    return f"{name:<24}{marks}  {kept}%  {gone:>5}/{total:<6}{broken:>5}" + (f"{seconds:>7.1f}s" if seconds is not None else "")


HEAD = f"{'kind':<24}" + "  ".join(f"{c:<5}" for c in CHECKS) + "   kept   lost/words  broken"


def main(argv):
    import tempfile                                                                 # noqa: PLC0415
    import time                                                                     # noqa: PLC0415
    from pathlib import Path                                                        # noqa: PLC0415
    args = list(argv)
    full = "--full" in args and not args.remove("--full")
    root = Path(__file__).resolve().parent.parent
    if "--reader" in args:
        at = args.index("--reader")
        root = Path(args[at + 1]).resolve()
        del args[at:at + 2]
    sys.path.insert(0, str(root / "tools"))
    import shelf                                                                    # noqa: PLC0415
    import split_pdf                                                                # noqa: PLC0415
    print(f"reader: {split_pdf.__file__}\n{HEAD}")
    right = Counter()
    names = args or list(KINDS)
    for name in names:
        key = KINDS[name]()
        with tempfile.TemporaryDirectory() as td:
            start = time.monotonic()
            got = read(key, split_pdf, shelf, Path(td))
            verdict, counts = judge(key, got)
        print(row(name, verdict, counts, time.monotonic() - start), flush=True)
        right.update(c for c in CHECKS if not verdict[c])
        right["all"] += not any(verdict.values())
        if full:
            print("".join(f"      {c}: {t}\n" for c, t in verdict.items() if t) + f"      it says: {got['say']}")
    print(f"{'right':<24}" + "  ".join(f"{right[c]:<5}" for c in CHECKS) + f"   all five: {right['all']} of {len(names)}")


if __name__ == "__main__":
    main(sys.argv[1:])
