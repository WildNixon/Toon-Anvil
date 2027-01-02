"""Read a PDF by how it looks, and find the subclasses in it.

split_pdf.py works on plain text, and in plain text a feature's title is one
more short line. On the page it is bold, or larger, or in small capitals, and
that is how a person finds it. So this keeps the size, the weight and the place
of every line, and puts titles over their text the way the page does.

    read_page(page)      one pdfplumber page -> its lines, in reading order
    Document(pages)      all pages: no headers and footers, titles, paragraphs
    find_subclasses(doc) the records the app stores
"""
from __future__ import annotations

import hashlib
import math
import re
import zlib
from collections import Counter
from difflib import SequenceMatcher
from statistics import median

import pdf_blocks

LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
             "\ufb05": "st", "\ufb06": "st", "\u00a0": " ", "\u2007": " ", "\u202f": " ", "\u2019": "'",
             "\u2018": "'", "\u201c": '"', "\u201d": '"',
             # These have no shape: they say where a word may be cut, or which way it runs.
             **dict.fromkeys("\u200b\u200c\u200d\u200e\u200f\u2060\u2061\u2062\u2063\ufeff", "")}
LIG = str.maketrans(LIGATURES)
BULLET = re.compile(r"^[\u2022\u25cf\u25aa\u25e6\u2023\u00b7\u25a0\u25c6\uf0b7\uf0a7\u2217*]\s*|^[-\u2013]\s+")
BOLD = re.compile(r"bold|black|heavy|demi|[-,]bd\b", re.I)
ITALIC = re.compile(r"ital|obli", re.I)
SMALLCAPS = re.compile(r"small ?caps|caps\b|SC\b")


class Line:
    """One printed line, or one row of a table when it has more than one cell."""

    __slots__ = ("cells", "runs", "text", "size", "bold", "italic", "caps", "x0", "x1", "y", "page", "col",
                 "left", "right", "gap", "margin", "box", "grid", "row", "head",
                 "parts", "cut", "drawn", "note", "tints", "frame")

    def __init__(self, cells, page, col):
        self.cells = [c["text"] for c in cells]
        self.runs = [r for i, c in enumerate(cells) for r in ([(" ", False, False)] if i else []) + c["runs"]]
        self.text = " ".join(self.cells)
        self.size = max(c["size"] for c in cells)
        self.bold = all(c["bold"] for c in cells)
        self.italic = all(c["italic"] for c in cells)
        letters = [ch for ch in self.text if ch.isalpha()]
        self.caps = (len(letters) > 3 and all(ch.isupper() for ch in letters)) or all(c["caps"] for c in cells)
        self.x0, self.x1 = cells[0]["x0"], cells[-1]["x1"]
        self.y = cells[0]["y"]
        self.page, self.col = page, col
        self.left, self.right, self.gap, self.margin = self.x0, self.x1, 0.0, None
        self.box = None            # (page, which, how it is drawn)
        # A row of a table whose cells are drawn: which table, all its cells, and is it the heading.
        self.grid, self.row, self.head = None, None, False
        self.parts = cells
        self.cut = False           # it runs off the paper
        self.drawn = None          # a title that is a drawing of its letters: (how it looks, the line under it, that line's gap before)
        self.tints, self.frame = (), None      # how light each fill under it is, and the frame it stands in: _ground() asks
        self.note = False          # it is of a note set askew beside the text
        # Where each cell begins, for a table's columns.
        self.cells = [(c["text"], c["x0"], c["x1"]) for c in cells]


# --------------------------------------------------------------------------
# one page: letters -> lines in reading order
# --------------------------------------------------------------------------


# A symbol font uses the private codes too, and there U+F06C is a dot and no "l".
SYMBOLS = re.compile(r"symbol|dingbat|w[ei][bn]g?dings|awesome|icon|glyph|marlett", re.I)
VOWEL = re.compile(r"[aeiouy]", re.I)


# Adobe's old fonts of small capitals and of figures have codes of their own, and
# these are the same in every such font. The small capital "A" is the letter "a".
ADOBE = {**{chr(0xF730 + n): str(n) for n in range(10)}, **{chr(0xF761 + n): chr(97 + n) for n in range(26)},
         "\uf726": "&", "\uf721": "!", "\uf73f": "?", "\uf6dc": "1", "\uf001": "fi", "\uf002": "fl"}
# What two symbol fonts, which stand in every Windows, have under these codes.
SIGNS = {"symbol": {"\uf0b7": "\u2022", "\uf02d": "-", "\uf0b1": "\u00b1", "\uf0a3": "\u2264", "\uf0b3": "\u2265", "\uf0b4": "\u00d7", "\uf0ae": "\u2192",
                    **{chr(0xF030 + n): str(n) for n in range(10)}, "\uf02b": "+", "\uf028": "(", "\uf029": ")", "\uf02f": "/", "\uf03d": "="},
         "wingdings": {"\uf0a7": "\u25aa", "\uf09f": "\u2022", "\uf06c": "\u25cf", "\uf06e": "\u25a0", "\uf075": "\u25c6", "\uf0a8": "\u25e6", "\uf0d8": "\u2023", "\uf0e0": "\u2192"}}
CID = re.compile(r"\(cid:(\d+)\)")
LOST = "\ufffd"                  # stands in the text for a letter nobody can tell
# A shape without a code is kept apart by its font and its width until the whole book is read (Document._joined): each has a sign of its own in a range no book uses.
UNTOLD = re.compile("[\U000f0000-\U000ffffd]")
# Two or three letters that many fonts draw as one shape, and words everybody knows that prove which ones a shape is.
JOINED = ("ti", "tt", "ft", "fi", "fl", "ff", "ffi", "ffl", "th", "st", "ct", "tf", "fj")
KNOWN = set("""action actions reaction reactions until time times additional condition conditions option options creation position section duration concentration
    initiative abilities activities location direction attention function continue entire certain multiple notice native active positive
    attack attacks attacking attacker better battle little matter attuned attunement bottom letter letters written getting setting hitting putting
    after left often swift soft gift gifts craft crafted shift lift drift fifth fifteen fifty
    first find finds five fire finish finishes finished proficiency proficient proficiencies benefit benefits fight fighter fighting final field figure fill specific fine finger
    fly flying flat flame flames floor flow flesh reflex influence conflict flank
    effect effects off different affected affect suffer suffers difference offer effort staff stuff cliff
    difficult difficulty sufficient office officer shuffle muffled baffled
    the that this with they then their there other others than these those through three both another either strength something anything death
    must cast most still last just strength constitution start starts stand step stone instead against rest best first test long-standing
    object objects direct directly effect effects affected select selected contact exact expect protect respect perfect
    """.split())
COMMON = set("the of and to a in is you your it that on for with or as at by an from can this level hit".split())


DASHES = ("-", "\u00ad", "\u2010", "\u2011")


def _own_code(t):
    return len(t) == 1 and "\uf020" <= t <= "\uf0ff" and not "\uf07f" <= t <= "\uf0a0"


def _odd(t):
    """Is this no letter, but the number of one?"""
    return bool(CID.match(t)) or "\ue000" <= t[:1] <= "\uf8ff" or t[:1] == LOST


def _under(t, way):
    """The letter that stands under a code, if the font keeps its letters this way."""
    if way == "cid":                       # the order of the letters in most TrueType fonts: 3 is the space, 36 is "A"
        m = CID.fullmatch(t)
        n = int(m.group(1)) + 29 if m else 0
    else:
        n = ord(t) - way if len(t) == 1 else 0
    return chr(n) if 0x20 <= n <= 0x7E or way != "cid" and 0xA1 <= n <= 0xFF else None


def _spells(chars, way):
    """Do the letters make words, read this way? Letters that touch, with vowels among them."""
    words, last = [""], None
    for c in chars:
        ch = _under(c["text"], way) or ""
        if last is not None and ch.isalpha() and abs(c["bottom"] - last["bottom"]) < 1 and abs(c["x0"] - last["x1"]) < 0.2 * c["size"]:
            words[-1] += ch
        else:
            words.append(ch if ch.isalpha() else "")
        last = c if ch.isalpha() else None
    spelled = sum(len(w) for w in words if len(w) > 2 and VOWEL.search(w) and len(set(w.lower())) > 2)
    if spelled <= 0.5 * sum(map(len, words)):
        return False
    # The usual place of the codes needs no more. Another one has to give words that everybody knows.
    return way == 0xF000 or sum(1 for w in words if w.lower() in COMMON) >= max(2, 0.1 * sum(1 for w in words if w))


def _side_by(chars):
    """Letters of a font the page does not hold have no width, and lie on one another: they are set side by side."""
    last, n = None, 0
    for c in chars:
        if c.get("adv", 1) or c["x1"] != c["x0"]:
            last = None
            continue
        at = c["x0"], c["bottom"]
        n = n + 1 if at == last else 0
        last = at
        c["x0"], c["x1"] = at[0] + 0.45 * n * c["size"], at[0] + 0.45 * (n + 1) * c["size"]


def plain_letters(chars: list[dict], proved: dict | None = None) -> None:
    """Put right, in place, the letters of a page before anybody reads them.

    Some title fonts keep "A" under the private code U+F041. Such a font is told
    from one of symbols by its name, and by what it spells: letters that touch,
    with vowels among them. `proved` keeps what one page has shown for the next
    ones, where the font may have a number only. And a title with a shadow is
    printed twice, a hair apart: the second is dropped, and the one that stays
    knows it (`twice`)."""
    proved = {} if proved is None else proved
    _side_by(chars)
    coded = {}
    for c in chars:
        t, font = c.get("text") or "", c.get("fontname") or ""
        if t in ADOBE and not SYMBOLS.search(font) and font not in proved:
            c["text"] = ADOBE[t]
        elif t and _odd(t) and not SYMBOLS.search(font):
            coded.setdefault(font, []).append(c)
    for font, mine in coded.items():
        way = proved.get(font)
        if way is None:
            for way in (0xF000, 0xE000, "cid"):
                part = [c for c in mine if (_own_code(c["text"]) if way == 0xF000 else _under(c["text"], way))]
                if part and _spells(part, way):
                    proved[font] = way
                    break
            else:
                continue
        for c in mine:
            c["text"] = _under(c["text"], way) or c["text"]
    # The shadow: the same letter of the same font, nearer than two letters can stand.
    seen, drop = {}, set()
    for i, c in enumerate(chars):
        t = c.get("text") or ""
        if not t.strip():
            continue
        # A shadow may hang lower than it is wide, straight under its letter.
        near, low = 0.15 * c["size"], 0.25 * c["size"]
        key = (t, c.get("fontname"), round(c["size"], 1))
        at_x, at_y = c["x0"], c["bottom"]
        twin = next((o for x in range(int((at_x - near) // 4), int((at_x + near) // 4) + 1) for y in range(int((at_y - low) // 4), int((at_y + low) // 4) + 1)
                     for o in seen.get((key, x, y), ())
                     if abs(o["x0"] - at_x) < near and abs(o["bottom"] - at_y) < (low if abs(o["x0"] - at_x) < 0.02 * c["size"] else near)), None)
        if twin:
            twin["twice"] = True
            drop.add(i)
        else:
            seen.setdefault((key, int(at_x // 4), int(at_y // 4)), []).append(c)
    if drop:
        chars[:] = [c for i, c in enumerate(chars) if i not in drop]


def _untold(t):
    return t == LOST or bool(UNTOLD.fullmatch(t))


def _sign(t, font):
    """What a code says that no letter was found for: a dot, a sign, LOST, or nothing for a drawing out of a symbol font."""
    if not _odd(t):
        return t
    for name, signs in SIGNS.items():
        if t in signs and (name in font.lower() or signs[t] in "\u2022\u25aa"):
            return signs[t]
    return "" if SYMBOLS.search(font) else LOST


def whole_sheet(page):
    """The page with a size that can be true. A PDF may name any two corners of its paper,
    and the reader of its letters wants the lower left one first."""
    at = page.page_obj
    try:
        x0, y0, x1, y1 = (float(x) for x in at.mediabox)
    except (TypeError, ValueError):
        x0 = y0 = x1 = y1 = 0.0
    at.mediabox = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    if abs(x1 - x0) < 1 or abs(y1 - y0) < 1:           # no size at all: a sheet as most are
        at.mediabox = (0.0, 0.0, 612.0, 792.0)
        page.mediabox = page.cropbox = page.bbox = (0.0, 0.0, 792.0, 612.0) if page.rotation in (90, 270) else at.mediabox
    return page


def paper(page):
    """(left, top, right, foot) of what a person sees of the page: the sheet, or the part of it that is cut out in print."""
    x0, y0, x1, y1 = map(float, page.bbox)
    cut = getattr(page, "cropbox", None)
    if cut:
        a, b, c, d = max(x0, float(cut[0])), max(y0, float(cut[1])), min(x1, float(cut[2])), min(y1, float(cut[3]))
        if c - a > 0.2 * (x1 - x0) and d - b > 0.2 * (y1 - y0):
            return a, b, c, d
    return x0, y0, x1, y1


SHOWN = re.compile(rb"(?:\([^)]|<\s*[0-9A-Fa-f])[^\[\]]*\]?\s*(?:TJ|Tj|'|\")(?![A-Za-z])")


def damage(page):
    """"all" when nothing of what the page is made of can be opened, "part" when it breaks off
    in the middle, or None. To be asked before the letters are: what stands before the break is kept."""
    streams = [resolve(x) for x in (page.page_obj.contents or ())]
    found = None
    for x in streams:
        raw, names = getattr(x, "rawdata", None), [str(getattr(resolve(f), "name", f)) for f, _ in x.get_filters()] if hasattr(x, "get_filters") else []
        if not raw or names not in (["FlateDecode"], ["Fl"]) or getattr(x, "decipher", None):
            continue
        try:
            d = zlib.decompressobj()
            for n in range(0, len(raw), 4096):
                d.decompress(raw[n:n + 4096])
        except zlib.error as e:
            if "data check" in str(e):                 # only the sum at its end is wrong, and all of it is there
                continue
            d, out = zlib.decompressobj(), b""
            try:
                for n in range(0, len(raw), 32):
                    out += d.decompress(raw[n:n + 32])
            except zlib.error:
                x.data, x.rawdata = out, None
            found = "part" if out or len(streams) > 1 else "all"
    return found


def _says_nothing(page):
    """Are there words in what the page is made of, though not one letter came out of it?"""
    if page.chars:
        return False
    return any(SHOWN.search(x.get_data() or b"") for x in map(resolve, page.page_obj.contents or ()) if hasattr(x, "get_data"))


HIDDEN = re.compile(rb"(?<![\d.])3\s+Tr\b")


def _set_by_hand(page):
    """Were the letters set by whoever made the page? Their fonts are cut out and put into the file ("ABCDEF+Name").

    A program that reads a scan lays its letters under the picture, not to be seen, or in a font that every computer has."""
    solid = [c for c in page.chars if (c.get("text") or "").strip()]
    if sum(1 for c in solid if re.match(r"[A-Z]{6}\+", c.get("fontname") or "")) <= 0.6 * len(solid):
        return False
    return not any(HIDDEN.search(x.get_data() or b"") for x in map(resolve, page.page_obj.contents or ()) if hasattr(x, "get_data"))


def _angle(c) -> int:
    """How far a letter is turned, in degrees against the clock. A slope of a few degrees is none, but where the rest of the page is straight (_slanted)."""
    m = c.get("matrix")
    if c.get("slant"):
        return c["slant"] % 360
    if not m or not (m[0] or m[1]) or m[0] > 0 and abs(m[1]) < 0.15 * m[0]:
        return 0
    return round(math.degrees(math.atan2(m[1], m[0]))) % 360


def _cut_column(lines, x1) -> bool:
    """Mark a column of which only the first letters are on the paper: "At 15", "you le", "way of". Nothing of it can be read, and it is none of the text."""
    wide, found = {}, False
    for ln in lines:
        wide.setdefault(ln.col, []).append(ln)
    for mine in wide.values():
        size, lo, hi = median([ln.size for ln in mine]), min(ln.x0 for ln in mine), max(ln.x1 for ln in mine)
        if len(wide) > 1 and len(mine) > 11 and hi > x1 - 2 * size and hi - lo < 4.5 * size and lo > x1 - 7 * size and not any(ln.grid for ln in mine) \
                and sum(1 for ln in mine if re.search(r"[A-Za-z]{2}", ln.text)) > 0.7 * len(mine):
            for ln in mine:
                ln.note = "cut"
            found = True
    return found


def _slanted(page):
    """Mark the letters of a note that is set a little askew over a straight page, as if by hand: `slant`, in degrees.

    Each letter stands a little lower than the one before it, so among the straight lines they fall into the rows
    of the text beside them, letter by letter. A sheet that lies askew as a whole is no such thing, and neither is one word
    that a program read so in a scan."""
    solid = [c for c in page.chars if (c.get("text") or "").strip() and c.get("matrix") and c["matrix"][0] > 0 and not c.get("arc") and not _angle(c)]
    slope = {id(c): math.degrees(math.atan2(c["matrix"][1], c["matrix"][0])) for c in solid}
    if sum(1 for a in slope.values() if abs(a) < 0.3) < 0.6 * len(solid):
        return
    askew = Counter(round(a) for a in slope.values() if abs(a) >= 1.5)
    many = [a for a, n in askew.items() if sum(askew[b] for b in (a - 1, a, a + 1)) >= 20]
    for c in page.chars if many else ():
        m = c.get("matrix")
        if m and m[0] > 0 and not c.get("arc") and not _angle(c):
            a = math.degrees(math.atan2(m[1], m[0]))
            if abs(a) >= 1.5 and round(a) in many:
                c["slant"] = round(a)


class _Turned:
    """What stands on its side on a page, as a page of its own that stands upright."""

    rects = curves = lines = images = ()

    def __init__(self, page, angle, chars):
        cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        x0, top, x1, bottom = page.bbox
        # The paper's corners, seen that way up.
        corners = [(x * cos + y * sin, -x * sin + y * cos) for x in (x0, x1) for y in (0, bottom - top)]
        self.page_number = page.page_number
        self.note = any(c.get("slant") for c in chars)            # a note set askew, and no table on its side
        low, high = min(y for _, y in corners), max(y for _, y in corners)
        self.bbox = (min(x for x, _ in corners), 0.0, max(x for x, _ in corners), high - low)
        self.chars = []
        for c in chars:
            a, b, _, _, e, f = c["matrix"]
            long, size = c["adv"] * math.hypot(a, b), _tall(c)
            at, y = e * cos + f * sin, high - (-e * sin + f * cos)
            self.chars.append({**c, "x0": at, "x1": at + long, "size": size, "top": y - 0.8 * size, "bottom": y + 0.2 * size,
                               "matrix": (1, 0, 0, 1, at, high - low - y), "upright": True, "slant": None})


def _on_its_side(page):
    """The parts of a page whose letters are turned, each as a page that stands upright."""
    turned = {}
    for c in page.chars:
        angle = _angle(c) if (c.get("text") or "").strip() and not c.get("arc") else 0
        if angle and c["matrix"][0] * c["matrix"][3] - c["matrix"][1] * c["matrix"][2] > 0:
            turned.setdefault(next((a for a in turned if abs(a - angle) < 3), angle), []).append(c)
    return [_Turned(page, angle, mine) for angle, mine in turned.items()]


def _bent(page, number):
    """Words that run along a curve, as on a map or a badge: each a line of its own.

    Their letters follow one another closely, each a little more turned than the last.
    They are marked (`arc`), and nobody else reads them."""
    chars = [c for c in page.chars if c.get("matrix") and c.get("text")]
    if not any(_angle(c) for c in chars):
        return []
    runs, run = [], []
    for c in chars:
        last = run[-1] if run else None
        if last:
            a, b, _, _, e, f = last["matrix"]
            wide, turn = last["adv"], (math.degrees(math.atan2(c["matrix"][1], c["matrix"][0]) - math.atan2(b, a)) + 180) % 360 - 180
            # Where the next letter would stand on a straight line.
            off = math.hypot(c["matrix"][4] - e - wide * a, c["matrix"][5] - f - wide * b)
            if abs(turn) < 35 and off < 0.6 * _tall(c) and abs(_tall(c) - _tall(last)) < 1:
                run.append(c)
                continue
        runs.append(run)
        run = [c]
    out = []
    for run in [*runs, run]:
        turns = {round(math.degrees(math.atan2(c["matrix"][1], c["matrix"][0]))) for c in run}
        solid = [c for c in run if c["text"].strip()]
        if len(solid) < 4 or len(turns) < 0.5 * len(solid):
            continue
        text, last = "", None
        for c in run:
            if last and last["text"].strip() and c["text"].strip():
                a, b, _, _, e, f = last["matrix"]
                if math.hypot(c["matrix"][4] - e - last["adv"] * a, c["matrix"][5] - f - last["adv"] * b) > 0.2 * _tall(c):
                    text += " "
            text += _sign(c["text"], c.get("fontname") or "").translate(LIG)
            c["arc"], last = True, c
        text = re.sub(r"\s+", " ", text).strip()
        bold = bool(BOLD.search(solid[0].get("fontname") or ""))
        line = Line([{"text": text, "runs": [(text, bold, False)], "size": round(2 * _tall(solid[0])) / 2, "bold": bold, "italic": False, "caps": False,
                      "x0": min(c["x0"] for c in solid), "x1": max(c["x1"] for c in solid), "y": -max(c["matrix"][5] for c in solid)}], number, 5 + len(out))
        line.parts = None
        out.append(line)
    return out


def _tall(c):
    """How large a letter is printed, however it is turned."""
    a, b = c["matrix"][:2]
    long = math.hypot(a, b) or 1
    cos, sin = abs(a) / long, abs(b) / long
    long *= c["adv"]
    return (c["bottom"] - c["top"] - long * sin) / cos if cos > sin else (c["x1"] - c["x0"] - long * cos) / sin


def _too_small(page):
    """How small a letter has to be to be left out: one of a few that nobody can see beside the others.
    A whole sheet shrunk onto the page is read, however small."""
    sizes = [c["size"] for c in page.chars if (c.get("text") or "").strip()]
    usual = median(sizes) if sizes else 0
    small = sum(1 for x in sizes if x < 3)
    return 3 if small < 200 and usual >= 3 else 0.5


def _left_out(page):
    """How many letters nobody reads: far too small, or printed as in a mirror."""
    least = _too_small(page)
    return sum(1 for c in page.chars if (c.get("text") or "").strip() and not c.get("arc") and (
        c["size"] < least or _angle(c) and c["matrix"][0] * c["matrix"][3] - c["matrix"][1] * c["matrix"][2] < 0))


def _letters(page):
    x0, top, x1, bottom = page.bbox
    least = _too_small(page)
    out, chars = [], page.chars
    for i, c in enumerate(chars):
        t = c.get("text") or ""
        if t == "\x00" and 0.4 * c["size"] < c["x1"] - c["x0"] < 2 * c["size"] and any((x.get("text") or "").isalpha() for x in chars[max(0, i - 1):i + 2]) \
                and sum(x.get("text") == "\x00" for x in chars[max(0, i - 1):i + 2]) == 1:
            t = LOST                           # as wide as a letter and beside one: a shape the file has no letter for. A whole line of such signs is a stamp on the page
        if not t.strip("\x00") or not c.get("upright", True) or c["size"] < least or c.get("arc") or _angle(c):
            continue
        if c["x1"] < x0 or c["x0"] > x1 or c["bottom"] < top or c["top"] > bottom:
            continue
        m = c.get("matrix")
        t = "\u2022" if t == "(cid:127)" else _sign(t, c.get("fontname") or "").translate(LIG)      # the dot as reportlab writes it
        if t == LOST and c["size"] > 0 and c["x1"] > c["x0"]:
            # Which shape it is, as far as anybody can say: the same font and the same width.
            t = chr(0xF0000 + zlib.crc32(f"{c.get('fontname')}|{(c['x1'] - c['x0']) / c['size']:.3f}".encode()) % 0xFFFE)
        if len(t) > 1 and set(t) <= set(DASHES) and set(t) != {"-"}:           # one drawn hyphen that stands for several signs
            t = "-"
        if t:
            out.append({"t": t, "x0": c["x0"], "x1": c["x1"], "top": c["top"], "size": c["size"],
                        "y": -m[5] if m else c["bottom"], "font": c.get("fontname") or "", "twice": c.get("twice", False)})
    # Some programs write one hyphen as two or three signs, one of them a soft one.
    dashes = [c for a, b in zip(out, out[1:]) if a["t"] in DASHES and b["t"] in DASHES and a["t"] + b["t"] != "--" and "\u00ad" in a["t"] + b["t"] and abs(a["y"] - b["y"]) < 1 for c in (a, b)]
    if dashes:
        same = {id(c) for c in dashes}
        keep, before = [], None
        for c in out:
            if id(c) in same and before is not None and id(before) in same and abs(c["x0"] - before["x1"]) < 0.7 * c["size"] and abs(c["y"] - before["y"]) < 1:
                before["x1"] = max(before["x1"], c["x1"])
                continue
            if id(c) in same:
                c["t"] = "-"
            keep.append(c)
            before = c
        out = keep
    # A raised "TM" is no word.
    usual = median(c["size"] for c in out) if out else 0
    drop = {id(c) for a, b in zip(out, out[1:]) if a["t"] + b["t"] == "TM" and max(a["size"], b["size"]) < 0.75 * usual for c in (a, b)}
    return [c for c in out if id(c) not in drop]


def _rows(chars):
    """Letters on one baseline are one row, across the whole page."""
    rows = []
    for c in sorted(chars, key=lambda c: c["y"]):
        if rows and c["y"] - rows[-1][-1]["y"] <= 1.0:
            rows[-1].append(c)
        else:
            rows.append([c])
    # "3rd" with a raised "rd" is one word on two baselines.
    for up, row in zip(rows, rows[1:]):
        # Measured against the letter it hangs on: the other column may have a title there.
        ends = [(c["x1"], c["size"], c["y"]) for c in row if c["t"].strip()]
        for c in sorted(up, key=lambda c: c["x0"]):
            base = next(((s, y) for x, s, y in ends if abs(c["x0"] - x) < 1.5 and c["size"] < 0.85 * s and 0.1 * s < y - c["y"] < 0.7 * s), None)
            if base:
                ends.append((c["x1"], *base))
                up.remove(c)
                row.append(c)
    return [r for r in rows if any(c["t"].strip() for c in r)]


def _drop_caps(chars, body):
    """The one large letter a chapter begins with belongs to its first line."""
    big = [c for c in chars if c["size"] > 1.8 * body and c["t"].isalpha()]
    for cap in big:
        if any(o is not cap and o["t"].strip() and abs(o["y"] - cap["y"]) < 2 and o["size"] > 1.3 * body
               and abs(o["x0"] - cap["x1"]) < 1.2 * cap["size"] for o in chars):
            continue
        # In small capitals the first letter is as much larger as a capital is, and stands on the line of the others.
        if any(o is not cap and o["t"].isupper() and abs(o["y"] - cap["y"]) < 1 and cap["size"] < 1.6 * o["size"] and -1 < o["x0"] - cap["x1"] < 0.3 * o["size"] for o in chars):
            continue
        beside = [o for o in chars if o is not cap and o["t"].strip() and o["size"] < 1.3 * body
                  and cap["y"] - 0.75 * cap["size"] < o["y"] <= cap["y"] + 2
                  and -3 < o["x0"] - cap["x1"] < 0.6 * cap["size"]]
        if beside:
            first = min(beside, key=lambda o: (round(o["y"]), o["x0"]))
            if cap["t"] in "AI":
                first["cap"] = True            # "A tall ..." and "Atall" look alike here
            cap.update(size=first["size"], y=first["y"], x1=first["x0"], x0=first["x0"] - 0.5 * first["size"],
                       font=first["font"])


def _gaps(row):
    """(x0, x1) of every stretch of a row that words cover, small spaces included."""
    out = []
    for c in row:
        if not c["t"].strip():
            continue
        if out and c["x0"] - out[-1][1] <= 0.75 * c["size"]:
            out[-1][1] = max(out[-1][1], c["x1"])
        else:
            out.append([c["x0"], c["x1"]])
    return out


def _gutters(spans, left, right):
    """Where the page is cut into columns: the x that text keeps clear of."""
    width = right - left
    if width < 180 or len(spans) < 5:
        return []
    few = 8 if width < 250 else 3         # a small card has to show it better
    if width > 430 and (even := _even(spans, left, right)):
        return even
    best = None
    for i in range(45):
        x = left + width * (0.28 + i * 0.01)
        blocked = lefts = rights = both = short = 0
        ly, ry, firsts = [], [], Counter()
        for y, row in spans:
            sides = [s for s in row if s[1] > left and s[0] < right]
            if len(sides) > 4:                # a wide table over all columns speaks for none
                continue
            if any(a < x < b for a, b in sides):
                blocked += 1
                continue
            a = [s for s in sides if s[1] <= x]
            b = [s for s in sides if s[0] >= x]
            if a and a[-1][1] - a[0][0] > 0.2 * width:
                lefts += 1
                ly.append(y)
            if b and b[-1][1] - b[0][0] > 0.2 * width:
                rights += 1
                ry.append(y)
            if a and b:
                both += 1
                short += b[-1][1] - b[0][0] < 0.75 * max(right - x, x - left)
                if len(a) > 1:
                    firsts[round(a[0][0]), round(a[1][0])] += 1
        # Prose on both sides, side by side: a table's narrow first column is not that.
        if lefts < few or rights < (few if few > 3 else 2) or few > 3 and blocked > 0.1 * (lefts + rights) or max(ly) < min(ry) or max(ry) < min(ly) or blocked > lefts + rights:
            continue
        # One table over the whole width: every row has all its cells, the first ones stand in two columns, and the last is no line of prose.
        if both > 5 and both >= 0.85 * max(lefts, rights) and short > 0.8 * both and firsts and firsts.most_common(1)[0][1] > 0.7 * both:
            continue
        # A short table without drawn lines: its rows stand on both sides, and their last cells are no lines of prose. A title and the end of a paragraph over it may stand on one side.
        if 3 <= both <= 5 and lefts + rights - 2 * both <= 2 and short >= both and firsts and firsts.most_common(1)[0][1] > 0.7 * both:
            continue
        # The widest clear band wins, and its middle is the cut.
        if best is None or blocked < best[0]:
            best = [blocked, [x]]
        elif blocked == best[0] and x - best[1][-1] < 0.015 * width:
            best[1].append(x)
    if not best:
        return []
    x = median(best[1])
    if sum(1 for _, row in spans if any(a < x < b for a, b in row)) > best[0]:
        x = best[1][0]                    # the dots of a list stand between two clear bands: they begin the column on the right
    more = []
    if width > 700:                       # three columns, or two pages side by side
        more = _gutters(spans, left, x) + _gutters(spans, x, right)
    elif width > 430 and not 0.4 < (x - left) / width < 0.6:
        # Three columns on an upright page: the cut left one of them whole, and the other two must be as wide.
        low, high = (x, right) if x - left < right - x else (left, x)
        one = min(x - left, right - x)
        more = [m for m in _gutters(spans, low, high) if abs((m - low) - one) < 0.12 * one and abs((high - m) - one) < 0.12 * one]
    return sorted([x, *more])


def _even(spans, left, right):
    """The cuts of a page of four or five narrow columns of text, as an index has: all of them as wide, or none."""
    for n in (4, 5):
        cuts, low = [], left
        while len(cuts) < n - 1 and low is not None:
            low = _clear(spans, low, low + (right - low) / (n - len(cuts)))
            cuts.append(low)
        if low is None:
            continue
        edges = [left, *cuts, right]
        wide = [b - a for a, b in zip(edges, edges[1:])]
        if max(wide) < 1.25 * min(wide) and all(_filled(spans, a, b) for a, b in zip(edges, edges[1:])):
            return cuts
    return []


def _clear(spans, low, near):
    """The middle of the band near this x that the text on both sides keeps clear of, or None."""
    free, best = [], None
    for i in range(-10, 11):
        x = near + 0.015 * i * (near - low)
        blocked = sum(1 for _, row in spans if any(a < x < b for a, b in row))
        if best is None or blocked < best:
            best, free = blocked, [x]
        elif blocked == best:
            free.append(x)
    return median(free) if best <= 0.1 * len(spans) else None


def _filled(spans, low, high):
    """Do most lines fill this column, as text does and the cells of a table do not?"""
    mine = [m for m in ([s for s in row if s[0] >= low - 2 and s[1] <= high + 2] for _, row in spans) if m]
    wide = [m[-1][1] - m[0][0] if len(m) == 1 else 0 for m in mine]
    return len(mine) > 14 and max(wide) > 0.6 * (high - low) and sum(1 for w in wide if w > 0.7 * max(wide)) > 0.6 * len(wide)


def _cell(chars, body):
    """Letters -> one cell: its words, and how they look."""
    chars = sorted(chars, key=lambda c: c["x0"])
    # Behind two letters drawn as one some files put a space that takes no room: the next letter stands where it would without it.
    solid = [c for c in chars if c["t"].strip()]
    tight = {id(a): b for a, b in zip(solid, solid[1:]) if len(a["t"]) > 1 and b["t"].isalpha() and b["x0"] - a["x1"] < 0.08 * a["size"]}
    if tight:
        kept, until = [], None
        for c in chars:
            if until is None or c["t"].strip():
                kept.append(c)
                until = tight.get(id(c))
        chars = kept
    apart = [b["x0"] - a["x1"] for a, b in zip(solid, solid[1:]) if b["x0"] > a["x0"]]
    # Titles are sometimes set with air between all their letters.
    air = max(0.0, median(apart)) if len(apart) > 3 else 0.0
    # A narrow font may have no sign for the space, and set its words a hair apart: letters touch, and words stand at a tenth of their height or more.
    wide = 0.2
    em = median(c["size"] for c in solid)
    if len(solid) > 7 and len(solid) == len(chars) and air < 0.02 * em:
        near, far = [g / em for g in apart if g <= 0.1 * em], [g / em for g in apart if 0.1 * em < g <= 0.25 * em]
        if far and len(far) * 2 <= len(apart) and max(near, default=0.0) < 0.04:
            wide = 0.1
    runs, prev, twice = [], None, 0
    for c in chars:
        style = (bool(BOLD.search(c["font"])), bool(ITALIC.search(c["font"])))
        twice += c["twice"]
        if prev is not None:
            if c["t"] == prev["t"] and c["t"].strip() and c["x0"] - prev["x0"] < 0.15 * c["size"]:
                twice += 1                # printed twice, a hair apart: that is how some make bold
                continue
            if c.get("cap") and prev["t"] in "AI":
                runs[-1][0] += "\u2060"
            space = c["x0"] - prev["x1"] > air + wide * min(c["size"], prev["size"])
            if space and prev["t"].strip() and c["t"].strip():
                runs[-1][0] += " "
        if runs and (tuple(runs[-1][1:]) == style or not c["t"].strip()):
            runs[-1][0] += c["t"]
        else:
            runs.append([c["t"], *style])
        prev = c
    # A soft hyphen shows at the end of a line alone.
    runs = [[re.sub("\u00ad+(?=\\w)", "", r[0]), *r[1:]] for r in runs]
    text = "".join(r[0] for r in runs)
    if air > 0.12 * body and " " in text:   # A S H   W A R D E N, with real spaces between
        parts = text.split()
        if len(parts) > 3 and all(len(p) == 1 for p in parts):
            text = "".join(parts)
            runs = [[text, *runs[0][1:]]]
    count = Counter(round(c["size"] * 2) / 2 for c in solid)
    size = count.most_common(1)[0][0]
    letters = [c for c in solid if c["t"].isalpha()]
    if letters and all(c["t"].isupper() for c in letters):
        size = max(size, max(c["size"] for c in letters))      # small capitals: the tall ones tell
    bold = twice > len(solid) / 3 or sum(len(r[0]) for r in runs if r[1]) > 0.9 * len(text)
    return {"text": re.sub(r"\s+", " ", text).strip(), "runs": [(r[0], r[1] or bold, r[2]) for r in runs],
            "size": size, "bold": bold,
            "italic": sum(len(r[0]) for r in runs if r[2]) > 0.8 * len(text),
            "caps": all(SMALLCAPS.search(c["font"]) for c in letters) if letters else False,
            "x0": solid[0]["x0"], "x1": max(c["x1"] for c in solid), "y": median(c["y"] for c in solid)}


def _dots(page, chars):
    """The dots of a list that are drawn and not written, as letters where they stand."""
    marks = []
    for d in [*page.curves, *page.rects]:
        w, h = d["x1"] - d["x0"], d["y1"] - d["y0"]
        if 1.5 < w < 8 and 0.7 < w / max(h, 0.1) < 1.4 and (d.get("fill") or d.get("stroke")):
            marks.append((d["x0"], d["x1"], -d["y1"], -d["y0"]))
    if len(marks) > 400:                       # a pattern, or a drawing
        return
    solid = [c for c in chars if c["t"].strip()]
    for x0, x1, top, foot in marks:
        middle = (top + foot) / 2
        if any(c["x0"] - 0.5 < (x0 + x1) / 2 < c["x1"] + 0.5 and c["y"] - 0.9 * c["size"] < middle < c["y"] + 0.3 * c["size"] for c in solid):
            continue                           # a piece of a letter that is drawn as well as written
        row = [c for c in solid if 0 <= c["y"] - middle < 0.8 * c["size"]]
        after = min((c for c in row if c["x0"] >= x1 - 0.5), key=lambda c: c["x0"], default=None)
        if after is None or after["x0"] - x1 > 1.6 * after["size"] or x1 - x0 > 0.7 * after["size"] \
                or BULLET.match(after["t"]) or any(-0.5 * c["size"] < x0 - c["x1"] < 1.2 * c["size"] for c in row):
            continue
        chars.append({"t": "\u2022", "x0": x0, "x1": x1, "top": top, "size": after["size"], "y": after["y"], "font": "", "twice": False})


def _crosses(row, edges):
    """Does a letter of the row stand on the edge between two cells?"""
    return any(c["x0"] < e - 1 and c["x1"] > e + 1 for c in row if c["t"].strip() for e in edges)


def _tight(row, edges):
    """Do its words go on over an edge as one text does?"""
    solid = [c for c in sorted(row, key=lambda c: c["x0"]) if c["t"].strip()]
    if edges and re.fullmatch(r"\d+[-\u2013]?\d*", "".join(c["t"] for c in solid if c["x1"] <= edges[0] + 1)):
        return False                       # the number of a row may stand close to its text
    return any(a["x1"] <= e + 1 and b["x0"] >= e - 1 and b["x0"] - a["x1"] < 0.5 * a["size"] for a, b in zip(solid, solid[1:]) for e in edges)


def _spread(row, edges):
    """{column: its letters}. Words of a heading that stand over several columns go to the first."""
    out, now = {}, []
    ordered = sorted(row, key=lambda c: c["x0"])
    solid = [c for c in ordered if c["t"].strip()]
    # The sign of a space goes with the letter before it: a narrow one is all that parts two words.
    blank, last = {}, None
    for c in ordered:
        if c["t"].strip():
            last = c
        elif last is not None:
            blank.setdefault(id(last), []).append(c)
    at = lambda c: sum(1 for e in edges[1:-1] if (c["x0"] + c["x1"]) / 2 > e)        # noqa: E731
    for c, after in zip(solid, [*solid[1:], None]):
        now.append(c)
        if after is None or after["x0"] - c["x1"] > 0.8 * c["size"]:
            # Also where the edge falls between two letters of a word in a heading.
            whole = _crosses(now, edges[1:-1]) or all(BOLD.search(x["font"]) for x in now) and any(
                at(a) != at(b) and b["x0"] - a["x1"] < 0.12 * a["size"] for a, b in zip(now, now[1:]))
            for x, nxt in zip(now, [*now[1:], None]):
                col = at(now[0]) if whole else at(x)
                out.setdefault(col, []).append(x)
                if nxt is not None and (whole or at(nxt) == col):
                    out[col].extend(blank.get(id(x), ()))
            now = []
    return out


def _shaded_tables(page, chars, body):
    """Tables whose rows are shaded, cell by cell: [(x0, x1, top, [Line-like rows])], and the letters left over.

    Every second row of such a table is drawn as one tinted box for each cell. The
    boxes say where the columns are and where a row ends, however many lines are in
    a cell, how narrow the columns are, or whether a gutter of the page runs through."""
    height = float(page.bbox[3] - page.bbox[1])
    cells = []
    for d in page.rects:
        if d.get("fill") and d["x1"] - d["x0"] > 6 and 0.8 * body < d["y1"] - d["y0"] < 0.5 * height and 0.5 < _shade(d.get("non_stroking_color"))[0] < 0.985:
            cells.append((round(-d["y1"]), -d["y1"], -d["y0"], d["x0"], d["x1"]))
    bands = []                                 # [top, foot, edges]
    for _, top, foot, x0, x1 in sorted(set(cells), key=lambda c: (c[0], c[3])):
        same = next((b for b in bands if abs(b[0] - top) < 1.2 and abs(b[1] - foot) < 1.2 and abs(b[2][-1] - x0) < 1.5), None)
        if same:
            same[2].append(x1)
        else:
            bands.append([top, foot, [x0, x1]])
    # One tinted cell alone, a line high: the name of a group of rows, where it stands at the left edge of a table.
    singles = [b for b in bands if len(b[2]) == 2 and b[1] - b[0] < 2.6 * body]
    bands = sorted((b for b in bands if len(b[2]) > 2), key=lambda b: (b[2][0], b[0]))
    if not bands:
        return [], chars

    def lines_in(x0, x1, top, foot):
        mine = [c for c in chars if x0 - 1 <= (c["x0"] + c["x1"]) / 2 <= x1 + 1 and top < c["y"] - 0.25 * c["size"] < foot]
        return [r for r in _rows(mine) if any(c["t"].strip() for c in r)]

    def solid(row):
        return [c for c in row if c["t"].strip()]

    def bold(row):
        return all(BOLD.search(c["font"]) or c["twice"] for c in solid(row))

    def y_of(row):
        return median(c["y"] for c in solid(row))

    def size_of(row):
        return median(c["size"] for c in solid(row))

    groups = []
    for b in bands:
        last = groups[-1] if groups else None
        if last and len(last[-1][2]) == len(b[2]) and all(abs(p - q) < 1.5 for p, q in zip(last[-1][2], b[2])) and b[0] > last[-1][1] - 1:
            between = lines_in(b[2][0], b[2][-1], last[-1][1], b[0])
            tail = next((n for n, r in enumerate(reversed(between)) if not bold(r)), len(between))      # its last lines in bold: the next one's heading
            if b[0] - last[-1][1] < 2 or (between and not any(_crosses(r, b[2][1:-1]) for r in between)
                                          and not any(len(_spread(r, b[2])) > 1 for r in between[len(between) - tail:])):
                last.append(b)
                continue
        groups.append([b])

    tables, used = [], set()                   # what is over a table is looked at after the table over it
    for bands in groups:
        edges = bands[0][2]
        x0, x1 = edges[0], edges[-1]
        rows, pads = [], []                    # (its lines of letters, is it a heading)
        for n, b in enumerate(bands):
            if n and b[0] - bands[n - 1][1] >= 2:
                rows.append((lines_in(x0, x1, bands[n - 1][1], b[0]), False))
            inside = lines_in(x0, x1, b[0], b[1])
            if inside:
                pads.append(y_of(inside[0]) - b[0])
            rows.append((inside, False))
        if not pads or any(_crosses(r, edges[1:-1]) for lines, _ in rows for r in lines):
            continue                           # tinted boxes, and no table
        kind = median(size_of(r) for lines, _ in rows for r in lines)
        # Upward: a row with no tint, and the heading.
        above, last_y = [], None
        for r in reversed(lines_in(x0, x1, bands[0][0] - 12 * body, bands[0][0])):
            near = bands[0][0] - y_of(r) < 1.6 * kind if last_y is None else last_y - y_of(r) < (2.4 if bold(r) and not bold(above[0]) else 1.4) * kind
            if not near or abs(size_of(r) - kind) > 1.1 or _crosses(r, edges[1:-1]) and not (bold(r) and above and len(_spread(r, edges)) > 1 or
                                                                                            bold(r) and above and bold(above[0]) and r[0]["x0"] > edges[1]):
                break
            above.insert(0, r)
            last_y = y_of(r)
        lead = next((n for n, r in enumerate(above) if not bold(r)), len(above))
        heading, first = above[:lead], above[lead:]
        if heading and max(len(_spread(r, edges)) for r in heading) < 2:
            heading, first = [], (above if first else [])       # a title, or the name at the middle of a row
        if first and not heading and not (len(first) == 1 and not _tight(first[0], edges[1:-1]) and len(_spread(first[0], edges)) == len(edges) - 1 and not first[0][0]["t"].isdigit()):
            first = []
        elif first and not heading:
            first, heading = [], first
        # Downward: the last row, when it is the turn of one with no tint.
        last, last_y = [], None
        for r in lines_in(x0, x1, bands[-1][1], bands[-1][1] + 14 * body):
            near = y_of(r) - bands[-1][1] < max(pads) + 1.5 if last_y is None else y_of(r) - last_y < 1.35 * kind
            if not near or _crosses(r, edges[1:-1]) or _tight(r, edges[1:-1]) or abs(size_of(r) - kind) > 1.1 \
                    or bold(r) and not (last and set(_spread(r, edges)) == {0}):
                break
            last.append(r)
            last_y = y_of(r)
        if len({k for r in last for k in _spread(r, edges)}) < 2:
            last = []
        rows = [(x, h) for x, h in [(heading, True), (first, False), *rows, (last, False)] if x]
        # The name of a group on its own tinted cell is a row of its own, and so is what stands over it and under it.
        groups_at = [b for b in singles if abs(b[2][0] - x0) < 1.5 and b[2][1] <= x1 + 1.5]
        if groups_at:
            apart = []
            for lines, is_head in rows:
                now = []
                for r in lines:
                    named = any(b[0] < y_of(r) - 0.25 * size_of(r) < b[1] for b in groups_at) and set(_spread(r, edges)) == {0}
                    if named:
                        apart += [(now, is_head)] if now else []
                        apart.append(([r], False))
                        now = []
                    else:
                        now.append(r)
                apart += [(now, is_head)] if now else []
            rows = apart
        out = []
        for lines, is_head in rows:
            made = []
            for k in range(len(edges) - 1):
                parts = []
                for r in lines:
                    mine = _spread(r, edges).get(k)
                    if mine:
                        parts.append(_cell(mine, body))
                text = ""
                for p in parts:
                    text = text + p["text"] if re.search(r"\w-$", text) else f"{text} {p['text']}".strip()
                made.append({"text": text, "runs": [(text, is_head, False)], "size": kind, "bold": is_head, "italic": False, "caps": False,
                             "x0": edges[k], "x1": edges[k + 1], "y": y_of(lines[0])})
            out.append((made, is_head))
            used.update(id(c) for r in lines for c in r)
        tables.append([x0, x1, -out[0][0][0]["y"], out])
    for t in tables:
        t[2] = -t[2]
    # The second half of a long table may stand beside the first: 7 to 12 beside 1 to 6.
    for t in list(tables):
        lead = [r[0][0]["text"] for r in t[3]]
        if t[3][0][1] or not lead[0].isdigit() or lead[0] in ("0", "1"):
            continue
        half = next((o for o in tables if o is not t and len(o[3][0][0]) == len(t[3][0][0]) and o[1] <= t[0] + 1 and t[0] - o[1] < 40
                     and o[3][-1][0][0]["text"].isdigit() and int(o[3][-1][0][0]["text"]) + 1 == int(lead[0])
                     and abs(next(r for r, h in o[3] if not h)[0]["y"] - t[3][0][0][0]["y"]) < 3 * body), None)
        if half:
            half[3].extend(t[3])
            tables = [o for o in tables if o is not t]
    return tables, [c for c in chars if id(c) not in used]


def _which(image):
    """What tells one picture from another: its own bytes. A browser writes the
    same paper into the file once more for every page, each under a new number."""
    stream = image.get("stream")
    data = getattr(stream, "rawdata", None) or getattr(stream, "data", None)
    if data:
        return hashlib.sha1(data).hexdigest()
    return getattr(stream, "objid", None) or id(image)


def _typed(page):
    """What a person typed into the boxes of a form, as letters where the box stands."""
    out = []
    for note in _notes(page):
        try:
            out += _typed_in(page, note)
        except (TypeError, ValueError, KeyError, AttributeError, ArithmeticError, RecursionError):
            continue
    return out


def _notes(page):
    """The boxes, links and comments of a page, one by one: a broken one takes nothing else with it."""
    try:
        notes = resolve(page.page_obj.annots)
    except AttributeError:                     # a page turned upright by _on_its_side has none
        return
    if not isinstance(notes, (list, tuple)):
        return
    was = page.page_obj.annots
    try:
        for note in notes[:5000]:
            page.page_obj.annots = [note]
            try:
                got = page.annots
            except MemoryError:
                raise
            except Exception:                              # noqa: BLE001
                continue
            yield from got
    finally:
        page.page_obj.annots = was


def _typed_in(page, note):
    """The letters of one box."""
    out = []
    data = note.get("data") or {}
    parent, said, kind = data, None, None
    for _ in range(4):                     # a box may have its words from the one over it
        said = parent.get("V") if said is None else said
        kind = kind or parent.get("FT")
        parent = resolve(parent.get("Parent"))
        if not isinstance(parent, dict):
            break
    said = resolve(said)
    # A note typed onto the page itself is one more way to fill in a sheet.
    if getattr(data.get("Subtype"), "name", data.get("Subtype")) == "FreeText" and not int(data.get("F") or 0) & 34:
        said, kind = resolve(data.get("Contents")), "Tx"
    if hasattr(said, "get_data"):
        said = said.get_data()
    if str(getattr(kind, "name", kind)) not in ("Tx", "Ch") or not isinstance(said, (bytes, str)) or not said:
        return []
    if isinstance(said, bytes):
        said = said.decode("utf-16", "replace") if said[:2] in (b"\xfe\xff", b"\xff\xfe") else said.decode("cp1252", "replace")
    wide, tall = note["x1"] - note["x0"], note["bottom"] - note["top"]
    rows = [r.split() for r in re.split(r"[\r\n]+", said) if r.strip()]
    size = max(4.0, min(10.0, 0.7 * tall / max(1, len(rows))))
    lines = []
    for words in rows:                     # broken where the box ends
        lines.append("")
        for w in words:
            if lines[-1] and (len(lines[-1]) + len(w) + 1) * 0.5 * size > wide and tall > 2 * size:
                lines.append("")
            lines[-1] += " " * bool(lines[-1]) + w
    for n, line in enumerate(lines):
        y = note["top"] + (n + 1) * min(1.2 * size, tall / len(lines)) - 0.2 * size
        step = min(0.5 * size, wide / max(1, len(line)))
        out += [{"t": ch, "x0": note["x0"] + 2 + i * step, "x1": note["x0"] + 2 + (i + 1) * step, "top": y - 0.8 * size, "size": size,
                 "y": y - float(page.bbox[3]), "font": "", "twice": False} for i, ch in enumerate(line)]
    return out


def resolve(x):
    """What a PDF points to, where it only points."""
    while hasattr(x, "resolve"):
        x = x.resolve()
    return x


def _pictures(page):
    """[(which picture, left, top, right, foot)] on the paper, as parts of its width and height."""
    x0, y0, x1, y1 = paper(page)
    wide, high = x1 - x0 or 1, y1 - y0 or 1
    out = []
    for i in page.images[:3000]:
        at = [max(0.0, (i["x0"] - x0) / wide), max(0.0, (i["top"] - y0) / high), min(1.0, (i["x1"] - x0) / wide), min(1.0, (i["bottom"] - y0) / high)]
        if at[2] > at[0] and at[3] > at[1]:
            big = (at[2] - at[0]) * (at[3] - at[1]) > 0.3
            out.append((_which(i) if big else None, *at))
    return out


def covered(pictures, paper=()) -> float:
    """How much of a page its pictures cover, pieces of one put together. `paper` is no picture."""
    n = 40
    seen = set()
    # A scan may keep each printed line as a picture of its own, with the white between them left out.
    more = 0.5 if len(pictures) > 12 else 0
    for which, x0, y0, x1, y1 in pictures:
        if which is None or which not in paper:
            seen.update((x, y) for x in range(max(0, math.ceil(x0 * n - 0.5 - more)), min(n, math.floor(x1 * n + 0.5 + more)))
                        for y in range(max(0, math.ceil(y0 * n - 0.5 - more)), min(n, math.floor(y1 * n + 0.5 + more))))
    return len(seen) / (n * n)


def _drawn_titles(page, lines, number) -> int:
    """Put a line of LOST signs where a title is drawn and not written, and say how many letters that is.

    A program that turns a title's font into outlines leaves a row of filled shapes, each as large as a letter, and no letter in the file.
    Such a row stands where no written line stands, and its shapes are of different widths, as letters are and ornaments are not."""
    if not lines or not 3 < len(page.curves) < 3000:
        return 0
    body = median(ln.size for ln in lines)
    shapes = []
    for d in page.curves:
        w, h = d["x1"] - d["x0"], d["y1"] - d["y0"]
        if d.get("fill") and 0.35 * body < h < 45 and 0.3 < w < 2.6 * h and len(d.get("pts") or ()) > 4:
            shapes.append((d["x0"], d["x1"], -d["y1"], -d["y0"], str(d.get("non_stroking_color")), len(d["pts"])))
    if len(shapes) < 4:
        return 0
    shapes.sort()
    # The hole of an "O" is a shape inside a shape.
    outer = [a for i, a in enumerate(shapes) if not any(b is not a and b[0] - 0.3 <= a[0] and a[1] <= b[1] + 0.3 and b[2] - 0.3 <= a[2] and a[3] <= b[3] + 0.3 and (b[1] - b[0]) * (b[3] - b[2]) > (a[1] - a[0]) * (a[3] - a[2])
                                                    for b in shapes[max(0, i - 6):i + 6])]
    # Shapes that stand on one line, then those of them that stand side by side.
    bands, rows = [], []
    for a in sorted(outer, key=lambda a: a[3]):
        if bands and a[3] - bands[-1][-1][3] < 0.12 * max(a[3] - a[2], bands[-1][-1][3] - bands[-1][-1][2]):
            bands[-1].append(a)
        else:
            bands.append([a])
    for band in bands:
        band.sort()
        tall = max(a[3] - a[2] for a in band)
        mine = [a for a in band if a[3] - a[2] > 0.3 * tall]
        rows.append(mine[:1])
        for a in mine[1:]:
            if a[0] - max(x[1] for x in rows[-1]) < 1.2 * tall:
                rows[-1].append(a)
            else:
                rows.append([a])
    found = []
    for row in rows:
        row.sort()
        x0, x1, top, foot = row[0][0], max(a[1] for a in row), min(a[2] for a in row), median(a[3] for a in row)
        tall = max(a[3] - a[2] for a in row)
        if len(row) < 4 or tall < 0.6 * body or len({round((a[1] - a[0]) / tall, 1) for a in row}) < 3 or median(a[5] for a in row) < 7:
            continue
        if any(ln.x0 < x1 + 2 and ln.x1 > x0 - 2 and ln.y - 0.75 * ln.size < foot and ln.y > top for ln in lines):
            continue                                   # a drawing behind or beside written words
        # A title is set larger than the running words, begins where its column begins, and heads the lines under it.
        # A divider between two paragraphs is small or stands in the middle, and reads the same from both ends.
        look = tuple((round((a[1] - a[0]) / tall, 1), round((a[3] - a[2]) / tall, 1)) for a in row)
        under = [ln for ln in lines if ln.y > foot and ln.x0 < x1 and ln.x1 > x0 and not _untold(ln.text[:1])]
        nxt = min(under, key=lambda ln: ln.y) if under else None
        if tall < 0.74 * body or look == look[::-1] or not nxt or nxt.y - foot > 2.6 * max(tall / 0.7, body):
            continue
        edge = min(ln.x0 for ln in lines if ln.col == nxt.col)
        if abs(x0 - edge) > max(3.0, 0.3 * tall):
            continue
        text = ""
        for a, b in zip(row, [*row[1:], None]):
            text += LOST + (" " if b and b[0] - a[1] > 0.3 * tall else "")
        found.append((x0, x1, foot, tall, text, look))
    # The same drawing twice on a page is an ornament: two titles are not letter for letter alike.
    found = [f for f in found if not any(g is not f and _same_look(f[5], g[5]) for g in found)]
    if not found or len(found) > 30:
        return 0
    for x0, x1, foot, tall, text, look in sorted(found, key=lambda f: f[2]):
        size = round(tall / 0.7 * 2) / 2
        new = Line([{"text": text, "runs": [(text, False, False)], "size": size, "bold": False, "italic": False, "caps": False, "x0": x0, "x1": x1, "y": foot}], number, 0)
        new.parts, new.drawn = None, (look, None, 0.0)
        # Its place among the lines: over the first written line under it in its column, or after the last one over it.
        under = [ln for ln in lines if ln.y > foot and ln.x0 < x1 and ln.x1 > x0 and not _untold(ln.text[:1])]
        over = [ln for ln in lines if ln.y <= foot and ln.x0 < x1 and ln.x1 > x0]
        if under:
            nxt = min(under, key=lambda ln: ln.y)
            at = next(i for i, ln in enumerate(lines) if ln is nxt)
            new.col = nxt.col
            before = lines[at - 1] if at and lines[at - 1].col == nxt.col and lines[at - 1].y < foot else None
            new.gap = foot - before.y if before else 0.0
            new.drawn = (look, nxt, nxt.gap)
            nxt.gap = nxt.y - foot
            lines.insert(at, new)
        elif over:
            prev = max(over, key=lambda ln: ln.y)
            new.col, new.gap = prev.col, foot - prev.y
            lines.insert(next(i for i, ln in enumerate(lines) if ln is prev) + 1, new)
    return sum(f[4].count(LOST) for f in found)


def _same_look(a, b) -> bool:
    """Two rows of shapes that are one drawing: as many shapes, each as wide and as tall as its fellow."""
    return len(a) == len(b) and all(abs(x - y) < 0.15 for s, t in zip(a, b) for x, y in zip(s, t))


def _no_ornaments(pages):
    """The same drawing in several places of a book is its ornament, and no title of letters: it is taken out again."""
    rows = [ln for p in pages for ln in p["lines"] if getattr(ln, "drawn", None)]
    again = {id(ln) for ln in rows if any(b is not ln and _same_look(ln.drawn[0], b.drawn[0]) for b in rows)}
    for p in pages:
        for ln in [ln for ln in p["lines"] if id(ln) in again]:
            _, nxt, gap = ln.drawn
            if nxt is not None:
                nxt.gap = gap
            p["lines"].remove(ln)
            p["lost"] = max(0, p.get("lost", 0) - ln.text.count(LOST))


def read_page(page, number: int) -> dict:
    """{lines, height, picture, ...}. `picture` is a page with nothing to read; whether a
    page with a few words is one too, only the whole document can tell (Document._pictures)."""
    typed, bent = _typed(page), _bent(page, number)
    _slanted(page)
    chars = [*_letters(page), *typed]
    height = float(page.bbox[3] - page.bbox[1])
    pictures = _pictures(page)
    lost = sum(1 for c in chars if _untold(c["t"]))
    solid = sum(1 for c in chars if c["t"].strip())
    got = {"lines": [], "height": height, "picture": False, "number": number, "pictures": pictures, "lost": lost, "garbled": False,
           "typed": len({c["y"] for c in typed}), "drawn": bool(page.images) or len(page.curves) > 5, "letters": solid, "curves": len(page.curves),
           "leftOut": _left_out(page), "broken": None, "set": bool(page.images) and _set_by_hand(page)}
    if solid > lost:
        got.update(_read(page, chars, number))
        got["lost"] += _drawn_titles(page, got["lines"], number)
    got["lines"] = [*got["lines"], *bent]
    for n, part in enumerate(_on_its_side(page), 1):
        chars = _letters(part)
        if not any(c["t"].strip() and not _untold(c["t"]) for c in chars):
            continue
        lines = _read(part, chars, number)["lines"]
        got["letters"] += len(chars)
        for ln in lines:
            ln.col += 10 * n
            ln.note = part.note
            # A name on the outer edge is a running head like any other.
            ln.margin = "side" if len(lines) < 4 and len(chars) < 80 else None
        got["lines"] += lines
    # A page of letters that say nothing is not read, though the few good lines of it are kept.
    if lost > 0.3 * solid:
        got["garbled"] = True
        got["lines"] = [ln for ln in got["lines"] if sum(map(_untold, ln.text)) <= 0.3 * len(ln.text)]
    if not got["lines"] and not got["garbled"]:
        got["picture"] = bool(page.images) or len(page.curves) > 100
        if not got["picture"] and _says_nothing(page):
            got["broken"] = "all"
    return got


def plain_page(text: str, number: int) -> dict:
    """What read_page gives, for a page of which only the words could be had."""
    lines = []
    for n, t in enumerate(x.strip() for x in text.split("\n")):
        if t:
            lines.append(Line([{"text": t.translate(LIG), "runs": [(t.translate(LIG), False, False)], "size": 10.0, "bold": False, "italic": False, "caps": False,
                                "x0": 54.0, "x1": 54.0 + 5 * len(t), "y": 12.0 * n - 700}], number, 0))
            lines[-1].parts, lines[-1].gap = None, 12.0 if n else 0.0
    return {"lines": lines, "height": 792.0, "picture": False, "number": number, "pictures": [], "lost": 0, "garbled": False, "typed": 0, "drawn": False,
            "letters": sum(len(re.sub(r"\s", "", ln.text)) for ln in lines), "curves": 0, "leftOut": 0, "broken": "order" if lines else "all", "failed": True}


def _read(page, chars, number: int) -> dict:
    """The lines of one page that stands upright, in the order a person reads them."""
    solid = [c for c in chars if c["t"].strip()]
    # The picture of a scan is cut to the page. Paper drawn for a web page hangs
    # over its edges, and is the same picture on page after page.
    x0, y0, x1, y1 = paper(page)
    size = (y1 - y0) * (x1 - x0)
    under = next((_which(i) for i in page.images if (min(i["x1"], x1) - max(i["x0"], x0)) * (min(i["bottom"], y1) - max(i["top"], y0)) > 0.8 * size
                  and i["x1"] - i["x0"] < 1.3 * (x1 - x0)), None)
    body = Counter(round(c["size"] * 2) / 2 for c in solid).most_common(1)[0][0]
    _drop_caps(chars, body)
    left, right = min(c["x0"] for c in solid), max(c["x1"] for c in solid)
    tables, chars = _shaded_tables(page, chars, body)
    _dots(page, chars)
    rows = [sorted(r, key=lambda c: c["x0"]) for r in _rows(chars)]
    spans = [(r[0]["y"], _gaps(r)) for r in rows]
    beside = [(c["y"], [[t[0], t[1]]]) for t in tables if t[1] - t[0] < 0.6 * (right - left) for r, _ in t[3] for c in r[:1]]
    cuts = _gutters(sorted(spans + beside, key=lambda s: s[0]), left, right)
    lines, waiting = [], [[] for _ in range(len(cuts) + 1)]

    def flush():
        for col in waiting:
            lines.extend(col)
            col.clear()

    def set_tables(until):
        """The tables that stand above this height, each where the page has it."""
        while tables and tables[0][2] < until:
            x0, x1, _, made = tables.pop(0)
            crossing = any(x0 + 3 < x < x1 - 3 for x in cuts)
            if crossing:
                over = [(k, col[-1]) for k, col in enumerate(waiting) if col and not col[-1].grid and 0 < made[0][0][0]["y"] - col[-1].y < 3 * col[-1].size
                        and (col[-1].bold or col[-1].size > body + 0.9)]
                name = waiting[over[0][0]].pop() if len(over) == 1 else None       # its title stands in one of the columns
                flush()
                if name:
                    name.col = -1
                    lines.append(name)
            col = -1 if crossing else sum(1 for x in cuts if (x0 + x1) / 2 > x)
            for cells, is_head in made:
                line = Line([c for c in cells if c["text"]] or cells[:1], number, col)
                line.grid, line.row, line.head = (number, x0, x1, made[0][0][0]["y"]), [c["text"] for c in cells], is_head
                (lines if crossing else waiting[col]).append(line)

    tables.sort(key=lambda t: (t[2], t[0]))
    # A box over all columns is read whole, before what stands under it.
    bands, inside = _wide_boxes(page, cuts, spans), None
    wide = [any(a < x < b for x in cuts for a, b in covered) for _, covered in spans]
    for order in (range(1, len(spans)), range(len(spans) - 2, -1, -1)):
        for i in order:                       # a row of a wide table, though no cell of it stands on the cut
            j = i - 1 if order.step > 0 else i + 1
            wide[i] = wide[i] or bool(cuts and wide[j] and min(len(spans[i][1]), len(spans[j][1])) > 4 and abs(spans[i][0] - spans[j][0]) < 3 * body)
    for (at, covered), row, over in zip(spans, rows, wide):
        set_tables(at)
        band = next((b for b in bands if b[0] < at < b[1]), None)
        if band != inside:
            flush()
            inside = band
        crossing = over
        parts = {}
        for c in row:
            col = 0 if crossing else sum(1 for x in cuts if (c["x0"] + c["x1"]) / 2 > x)
            parts.setdefault(col, []).append(c)
        if crossing:
            flush()                        # a line over all columns ends what is above it
        for col, part in sorted(parts.items()):
            cells, now = [], []
            for c in part:
                if not c["t"].strip() and not now:
                    continue
                last = next((p for p in reversed(now) if p["t"].strip()), None)
                if last and c["t"].strip() and c["x0"] - max(p["x1"] for p in now if p["t"].strip()) > 1.4 * c["size"]:
                    cells.append(now)
                    now = []
                now.append(c)
            if any(c["t"].strip() for c in now):
                cells.append(now)
            made = [x for x in (_cell(c, body) for c in cells) if x["text"]]
            if not made:
                continue
            # A list's dot stands apart from its words, and is no column.
            while len(made) > 1 and re.fullmatch(r"[\u2022\u25cf\u25aa\u25e6\u2023\u00b7\uf0b7\uf0a7o*-]|\d{1,2}[.)]", made[0]["text"]):
                dot = made.pop(0)
                made[0].update(text=f"{dot['text']} {made[0]['text']}", x0=dot["x0"],
                               runs=[(dot["text"] + " ", False, False), *made[0]["runs"]])
            line = Line(made, number, -1 if crossing else col)
            (lines if crossing else waiting[col]).append(line)
    set_tables(float("inf"))
    flush()
    lines = _rows_of_tables(_side_by_side(lines))
    for ln in lines:
        ln.parts = None
    for a, b in zip(lines, lines[1:]):
        b.gap = b.y - a.y if b.col == a.col and b.y > a.y else 0.0
    foot, x1 = float(page.bbox[3]), page.bbox[2]
    for ln in lines:
        at = ((ln.y + foot if ln.y < 0 else ln.y) - y0) / (y1 - y0 or 1)
        ln.cut = ln.x1 > x1 + 1
        ln.margin = "top" if at < 0.09 else "foot" if at > 0.915 else None
    _boxes(page, lines, body)
    # Words that run off the paper: a browser prints a column too many that way, cut through.
    off = sum(1 for c in solid if c["x1"] > x1 + 1) > 2
    off = _cut_column(lines, x1) or off
    return {"lines": lines, "under": under, "off": off}


def _shadow(d, page):
    """A box drawn a little larger under another one is its shadow, and nothing stands in it."""
    if len(page.rects) > 400:                  # a pattern or a map, and no box of text
        return False
    return any(o is not d and all(2 < x < 24 for x in (o["x0"] - d["x0"], d["x1"] - o["x1"], o["y0"] - d["y0"], d["y1"] - o["y1"])) for o in page.rects
               if o.get("fill"))


def _wide_boxes(page, cuts, rows):
    """(top, foot) of every tinted box or frame that stands over a cut between columns."""
    out = []
    height = float(page.bbox[3] - page.bbox[1])
    for d in [*page.rects, *page.curves] if cuts else []:
        top, foot = -d["y1"], -d["y0"]
        over = [x for x in cuts if d["x0"] < x - 60 and d["x1"] > x + 60]
        if not 40 < foot - top < 0.8 * height or not over:
            continue
        tinted = d.get("fill") and 0.5 < _shade(d.get("non_stroking_color"))[0] < 0.985 and not _shadow(d, page)
        # A frame drawn round two columns of the page changes nothing in their order.
        if tinted or (d.get("stroke") and any(a < x < b for at, covered in rows if top < at < foot for a, b in covered for x in over)):
            out.append((top, foot))
    return out


def _side_by_side(lines):
    """Two narrow lists beside each other in one column of the page: first the left one, then the right one.

    A table's cells stand on one line. The lines of two lists do so by chance, or both begin with a dot."""
    out, i = [], 0
    while i < len(lines):
        j = i
        while j + 1 < len(lines) and lines[j + 1].col == lines[i].col and lines[j + 1].y > lines[j].y and not lines[j + 1].grid \
                and lines[j + 1].y - lines[j].y < 2.6 * lines[j + 1].size:
            j += 1
        whole = lines[i:j + 1]
        i = j + 1
        left, right = min(ln.x0 for ln in whole), max(ln.x1 for ln in whole)
        best = None
        for step in range(15) if len(whole) > 9 and right - left > 150 else ():
            x = left + (0.3 + 0.03 * step) * (right - left)
            first = 0
            for n, ln in enumerate([*whole, None]):
                if ln is None or any(a - 5 < x < b + 5 for _, a, b in ln.cells):
                    run = whole[first:n]
                    on = [[c for ln in run for c in ln.cells if (c[1] > x) == side] for side in (False, True)]
                    both = sum(1 for ln in run if ln.cells[0][1] < x < ln.cells[-1][1])
                    dots = all(sum(1 for c in side if BULLET.match(c[0])) > 0.4 * len(side) for side in on)
                    if min(map(len, on)) > 4 and (both < 0.4 * min(map(len, on)) or dots) and all(len(ln.cells) < 3 for ln in run) \
                            and (best is None or n - first > best[1] - best[0]):
                        best = (first, n, x)
                    first = n + 1
        if best is None:
            out.extend(whole)
            continue
        first, n, x = best
        out.extend(whole[:first])
        for k, side in enumerate((False, True)):
            for ln in whole[first:n]:
                mine = [c for c in ln.parts if (c["x0"] > x) == side]
                if mine:
                    out.append(Line(mine, ln.page, ln.col + (k + 1) / 100))     # so that no line runs on into the next list
        for ln in whole[n:]:
            ln.col += 0.03
            out.append(ln)
    return out


def _rows_of_tables(lines):
    """A table whose cells are set to the middle of their row, and two lists side by side.

    A name of one line stands there between the two lines of its text, nearer
    than one line of a paragraph can follow another."""
    out, i = [], 0
    while i < len(lines):
        j, near = i, 0
        while j + 1 < len(lines) and not lines[j].grid and not lines[j + 1].grid and lines[j + 1].col == lines[i].col \
                and abs(lines[j + 1].size - lines[j].size) < 2 and 0 < lines[j + 1].y - lines[j].y <= 1.32 * min(lines[j].size, lines[j + 1].size):
            near += lines[j + 1].y - lines[j].y < 0.8 * lines[j].size
            j += 1
        run = lines[i:j + 1]
        i = j + 1
        # Three lines of text, and the name in the middle one's own line.
        whole = [k for k, ln in enumerate(run) if len(ln.cells) > 1]
        if len(whole) == 1 and 0 < whole[0] < len(run) - 1 and len(run) < 15:
            starts = [c[1] for c in run[whole[0]].cells[1:]]
            near = near or all(min(abs(ln.x0 - x) for x in starts) < 3 for k, ln in enumerate(run) if k != whole[0])
        if not near:
            out.extend(run)
            continue
        # The columns these lines keep to.
        cols = []
        for a, b in sorted((c[1], c[2]) for ln in run for c in ln.cells):
            if cols and a < cols[-1][1] + 2:
                cols[-1][1] = max(cols[-1][1], b)
            else:
                cols.append([a, b])
        if len(cols) < 2:
            out.extend(run)
            continue
        if len(run) > 14 or (len(cols) == 2 and all(len(ln.cells) == 1 for ln in run) and all(sum(1 for ln in run if a <= ln.x0 <= b) > 3 for a, b in cols)):
            if all(len(ln.cells) == 1 for ln in run):       # two lists, one after the other
                for n, (a, b) in enumerate(cols):
                    mine = [ln for ln in run if a <= ln.x0 <= b]
                    for ln in mine:
                        ln.col += (n + 1) / 100             # so that no line runs on into the next list
                    out.extend(mine)
            else:
                out.extend(run)
            continue
        cells = []
        for a, b in cols:
            mine = [(ln, c) for ln in run for c in ln.cells if a <= c[1] <= b]
            cells.append({"text": " ".join(c[0] for _, c in mine), "runs": [(" ".join(c[0] for _, c in mine), all(ln.bold for ln, _ in mine), False)],
                          "size": run[0].size, "bold": all(ln.bold for ln, _ in mine), "italic": False, "caps": False,
                          "x0": min(c[1] for _, c in mine), "x1": max(c[2] for _, c in mine), "y": run[0].y})
        row = Line(cells, run[0].page, run[0].col)
        row.y = median([ln.y for ln in run])
        out.append(row)
    return out


def _shade(colour):
    """(lightness, how far from grey) of a fill, whichever way the PDF says it."""
    c = [colour] if isinstance(colour, (int, float)) else list(colour or [])
    if not c or not all(isinstance(x, (int, float)) for x in c):
        return 0.0, 0.0
    if len(c) == 4:
        c = [(1 - x) * (1 - c[3]) for x in c[:3]]
    return sum(c) / len(c), max(c) - min(c)


def _boxes(page, lines, body):
    """Mark the lines that stand in a tinted box, a frame, or between two dark rules."""
    drawn = [d for d in [*page.rects, *page.lines, *page.curves] if d["x1"] - d["x0"] > 100]
    height = float(page.bbox[3] - page.bbox[1])
    found, rules, fills = [], [], []
    for d in sorted(drawn, key=lambda d: (round(d["x0"]), -d["y1"])):
        x0, x1, top, foot = d["x0"], d["x1"], -d["y1"], -d["y0"]
        light, tint = _shade(d.get("non_stroking_color") if d.get("fill") else d.get("stroking_color"))
        if foot - top < 2.5:
            if light < 0.4 and tint < 0.1:
                rules.append((x0, x1, top, foot))
        elif foot - top > 0.8 * height or (d.get("fill") and _shadow(d, page)):
            continue                       # the paper itself
        elif d.get("fill") and 0.5 < light < 0.985:
            fills.append((x0, x1, top, foot, round(light, 2)))
            last = found[-1] if found else None
            if last and last[4] == "fill" and abs(last[0] - x0) < 3 and abs(last[1] - x1) < 3 and top - last[3] < 2:
                last[3] = max(last[3], foot)       # one band for each line
            else:
                found.append([x0, x1, top, foot, "fill"])
        elif d.get("stroke") and foot - top > 15:
            found.append([x0, x1, top, foot, "frame"])
    i = 0
    while i + 1 < len(rules):
        a, b = rules[i], rules[i + 1]
        inside = [ln for ln in lines if a[0] - 3 <= ln.x0 and ln.x1 <= a[1] + 3 and a[3] < ln.y < b[2]]
        # Two rules round plain words are a frame; round a title they are ornament.
        if abs(a[0] - b[0]) < 3 and abs(a[1] - b[1]) < 3 and inside and len(inside) < 40 \
                and max(ln.size for ln in inside) < body + 0.9 and not any(ln.bold for ln in inside):
            found.append([a[0], a[1], a[2], b[3], "rules"])
            i += 1
        i += 1
    within = lambda x0, x1, top, foot: [ln for ln in lines if x0 - 3 <= ln.x0 and ln.x1 <= x1 + 3 and top - 1 < ln.y - 0.3 * ln.size < foot + 1]   # noqa: E731
    for n, (x0, x1, top, foot, how) in enumerate(found):
        inside = within(x0, x1, top, foot)
        if len(inside) > 1 or (inside and how == "rules"):
            for ln in inside:
                ln.box = ln.box or (page.page_number, n, how)
                if how != "fill":
                    ln.frame = ln.frame or (page.page_number, n, how)
    for *at, light in fills:
        for ln in within(*at):
            ln.tints = (*ln.tints, light)


# --------------------------------------------------------------------------
# levels, in all the ways people write them
# --------------------------------------------------------------------------

ORDINALS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
            "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()
NTH = rf"(?:\d{{1,2}}\s?(?:st|nd|rd|th)|{'|'.join(ORDINALS)})"
AT = rf"(?:({NTH})[-\s]+level|(?:level|lvl\.?)\s+(\d{{1,2}}))"
MARK = re.compile(rf"^\(?{AT}(?:\s+(.{{2,45}}?))??\s+(?:sub ?class\s+|class\s+)?(?:feature|ability|trait|talent)s?\)?[.:]?$", re.I)
# "Prerequisite: 6th-level Marsh Oath feature" under a feature of Marsh Oath says when it comes, and nobody chooses it. Of any other name the same words ask something of one who chooses.
ASKED = re.compile(r"^\W?prerequisites?\s*:\s*", re.I)
# What stands over a list to choose from.
CHOSEN = re.compile(r"\b(?:choose|pick|select|learn|gain)\b[^.:]{0,40}\b(?:of|from|among) (?:these|the following)\b|\b(?:choose|pick|select)\b[^.:]{0,60}\boptions?\b|\bof your choice\b[^.]{0,40}\b(?:options|below|following)\b", re.I)
MARK_ALONE = re.compile(rf"^\(?(?:at\s+|from\s+)?{AT}\+?\)?[.:]?$", re.I)
MARK_START = re.compile(rf"^\(?{AT}(?:\s+([A-Z][\w' \-]{{1,45}}?))?\s+feature\)?[.:]\s+(?=\S)", re.I)
TITLE_FIRST = re.compile(rf"^{AT}\s*(?:[:.|\-\u2013\u2014]\s*|\s+)(.{{2,}})$", re.I)
TITLE_LAST = re.compile(rf"^(.{{2,}}?)\s*[(\[,:|\-\u2013\u2014]\s*{AT}(?:\s+[\w' ]*?feature)?\s*[)\]]?$", re.I)
IN_TEXT = re.compile(
    rf"\b(?:at|by|reach|reached|reaching|hit|attain|from|starting|beginning|when you gain)\s+(?:the\s+)?{AT}"
    r"(?!\s*(?:spell|slot|or (?:lower|higher)))", re.I)


# Words that keep their hyphen where a line ends after it, and what may follow each: "one-quarter", "long-dead", "40-foot-high".
_COUNTED = r"(?!teen|ty\b|tieth|th\b|fold|self|some|ness|ther|dril|tacle|der|sion|nis)[a-z]{3,}"
LINKS = {**dict.fromkeys(("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twelve", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"), _COUNTED),
         "half": r"(?!ling|way|back)[a-z]{3,}", "long": r"dead|lasting|lived|range|term|forgotten|lost|standing|distance|ago|haired|legged|handled|suffering",
         "well": r"(?!ing|spring|ness)[a-z]{3,}", "self": r"(?!ish|less|same)[a-z]{3,}"}
UNITS = {"foot", "feet", "inch", "mile", "yard", "pound", "hour", "minute", "day", "year", "round", "gallon", "level", "sided"}


def level_from(m) -> int | None:
    raw = (m.group(1) or m.group(2)).lower()
    n = int(re.match(r"\d+", raw).group()) if raw[0].isdigit() else ORDINALS.index(raw) + 1
    return n if 1 <= n <= 20 else None


def level_in_text(text: str) -> int | None:
    """The level the first words of a feature give, if they speak to a hero."""
    head = text[:260]
    for m in IN_TEXT.finditer(head):
        if re.search(r"\bcast\b[^.]{0,30}$", head[:m.start()], re.I):
            continue
        if re.search(r"\b(?:you|your)\b", head[max(0, m.start() - 60):m.end() + 140], re.I):
            return level_from(m)
    # "At 15h level", "at 6 level": a slip of the pen.
    m = re.search(r"\b(?:at|by|reach|from|starting|beginning)\s+(?:the\s+)?(\d{1,2})(?:[a-z]{1,2})?[-\s]+level\b(?!\s*(?:spell|slot|or (?:lower|higher)))", head, re.I)
    if m and 1 <= int(m.group(1)) <= 20 and not re.search(r"\bcast\b[^.]{0,30}$", head[:m.start()], re.I) \
            and re.search(r"\b(?:you|your)\b", head[max(0, m.start() - 60):m.end() + 140], re.I):
        return int(m.group(1))
    return None


# --------------------------------------------------------------------------
# classes
# --------------------------------------------------------------------------

CLASSES = ("barbarian", "bard", "cleric", "druid", "fighter", "monk", "paladin", "ranger", "rogue",
           "sorcerer", "warlock", "wizard", "artificer", "blood hunter")
ANY_CLASS = "|".join(CLASSES)
# What the rules call a subclass of each class.
CATEGORY = {
    "barbarian": r"primal paths?|barbarian paths?", "bard": r"bard(?:ic)? colleges?",
    "cleric": r"divine domains?|cleric domains?", "druid": r"druid(?:ic)? circles?",
    "fighter": r"martial archetypes?|fighter archetypes?", "monk": r"monastic (?:traditions?|orders?)|warrior traditions?",
    "paladin": r"sacred oaths?|paladin oaths?", "ranger": r"ranger (?:archetypes?|conclaves?)|(?:hunter )?conclaves?",
    "rogue": r"roguish archetypes?|rogue archetypes?", "sorcerer": r"sorcerous (?:origins?|bloodlines?)|sorcerer origins?",
    "warlock": r"otherworldly patrons?|warlock patrons?", "wizard": r"arcane traditions?|wizard schools?|schools? of magic",
    "artificer": r"artificer specialists?", "blood hunter": r"blood hunter orders?",
}
SHAPE = {"barbarian": r"^path of\b", "bard": r"^college of\b", "cleric": r"\bdomain$", "druid": r"^circle of\b",
         "monk": r"^(?:way|warrior) of\b", "paladin": r"^oath of\b", "ranger": r"\bconclave$",
         "sorcerer": r"\b(?:bloodline|sorcery|origin)$", "warlock": r"\bpatron$", "wizard": r"^school of\b|\b(?:abjurer|evoker|diviner|illusionist)$"}
TERMS = {
    "barbarian": r"\brag(?:e|es|ing)\b", "bard": r"bardic inspiration", "cleric": r"divine strike|destroy undead|turn undead",
    "druid": r"wild shape", "fighter": r"second wind|action surge|superiority di", "monk": r"\bki\b|focus points?|flurry of blows|stunning strike",
    "paladin": r"divine smite|lay on hands|aura of protection", "ranger": r"favou?red enemy|hunter's mark|primeval awareness",
    "rogue": r"sneak attack|cunning action", "sorcerer": r"sorcery points?|metamagic",
    "warlock": r"your patron|pact magic|eldritch (?:blast|invocation)", "wizard": r"your spellbook|arcane recovery",
    "artificer": r"\binfus(?:e|ed|ions?)\b|replicate magic", "blood hunter": r"crimson rite|blood maledict",
}
PATTERN = {(3, 7, 10, 15, 18): "fighter", (3, 6, 11, 17): "monk", (3, 7, 15, 20): "paladin", (3, 7, 11, 15): "ranger",
           (3, 9, 13, 17): "rogue", (1, 6, 14, 18): "sorcerer", (3, 6, 14): "bard", (3, 5, 9, 15): "artificer",
           (1, 2, 6, 8, 17): "cleric", (1, 6, 10, 14): "warlock"}
# Titles that say what sort of thing follows, and are the name of nothing.
GENERIC = re.compile(
    rf"^(?:(?:the|an?)\s+)?(?:new\s+)?(?:(?:{ANY_CLASS})s?(?:'s?)?\s*)?(?:{'|'.join(CATEGORY.values())}|sub-?class(?:es)?(?:\s+(?:options?|features?))?"
    r"|archetypes?|class(?:es)?(?:\s+(?:features?|options?))?|features?|options?|overview|introduction|summary|homebrew|description"
    r"|table of contents|contents|chapter\s+\w+|part\s+\w+|appendix.*|playtest.*|unearthed arcana.*|player options)?\s*:?$", re.I)
JUNK = re.compile(r"^(?:credits?|change ?log|version.*|licen[sc]e.*|legal.*|art(?:ist|work)?(?: credits?)?|images?.*|"
                  r"(?:table of )?contents|design(?:er'?s?)? notes?|author'?s? notes?|notes?|thanks.*|special thanks|about .*|"
                  r"sources?|play ?test.*|feedback|quirks|open game licen[sc]e.*|patreon.*|support .*)$", re.I)


def class_named(title: str) -> tuple[str, str | None]:
    """"Way of the Ember (Monk)", "Monk: Way of the Ember" -> name, class."""
    t = title.strip(" :-\u2013\u2014")
    said = rf"(?:the\s+)?(?:new\s+)?({ANY_CLASS})s?(?:\s+(?:sub-?class|archetype|tradition|oath|patron|circle|college|domain|path|conclave|origin|school|specialist))?"
    for pat, name, cls in ((rf"^(.+?)\s*[(\[]\s*{said}\s*[)\]]", 1, 2), (rf"^{said}\s*[:|\-\u2013\u2014]\s*(.{{3,}})$", 2, 1),
                           (rf"^(.{{3,}}?)\s*[:|,\-\u2013\u2014]\s*(?:an?\s+)?{said}$", 1, 2)):
        m = re.match(pat, t, re.I)
        if m:
            return m.group(name).strip(), m.group(cls).lower()
    for c, words in CATEGORY.items():
        m = re.match(rf"^(?:{words})\s*[:|\-\u2013\u2014]\s*(.{{3,}})$|^(.{{3,}}?)\s*[(\[]\s*(?:{words})\s*[)\]]$", t, re.I)
        if m:
            return (m.group(1) or m.group(2)).strip(), c
    m = re.match(r"^sub-?class\s*[:|\-\u2013\u2014]\s*(.{3,})$", t, re.I)
    return (m.group(1), None) if m else (t, None)


ITEM_LINE = re.compile(r"^(?:wondrous item|weapon|armou?r|ring|rod|staff|wand|potion|scroll)\b[^.]{0,60}\b(?:common|uncommon|rare|legendary|artifact)(?: \(requires attunement[^)]*\))?$", re.I)
# What an item is, at the head of a line that says nothing else. It may go on in the next line, inside its bracket.
# What stands right under a name at the head of a page and belongs to nothing else: the kind of an item, the level of a spell and its first lines, what a feat asks.
FIRST_WORDS = re.compile(r"^(?:(?:wondrous items?|weapons?|armou?rs?|rings?|rods?|staffs?|staves|wands?|potions?|scrolls?)\b(?:\s*\([^)]{1,60}\))?\s*,\s*(?:very rare|uncommon|common|rare|legendary|artifact|unique|rarity varies|varies)\b"
                         r"|(?:\d(?:st|nd|rd|th)[- ]level|level \d) (?:abjuration|conjuration|divination|enchantment|evocation|illusion|necromancy|transmutation)\b"
                         r"|(?:abjuration|conjuration|divination|enchantment|evocation|illusion|necromancy|transmutation) cantrip\b"
                         r"|(?:prerequisites?|casting time|range|components|duration)\s*:)", re.I)
WHAT_IT_IS = re.compile(rf"^(?:an?|the|new)\s+(?:{ANY_CLASS})\s+(?:sub-?class|archetype|tradition|oath|patron|circle|college|domain|path|conclave|origin|school|specialist)$", re.I)
THING_LINE = re.compile(r"^(?:wondrous items?|weapons?|armou?rs?|shields?|rings?|rods?|staffs?|staves|wands?|potions?|scrolls?|ammunition)\b(?:\s*\([^)]{1,60}\))?\s*,\s*"
                        r"(?:very rare|uncommon|common|rare|legendary|artifact|unique|rarity varies|varies)\b\s*(?:(?:\(|,?\s*requires\b|or\b|,\s*(?:very rare|uncommon|rare|legendary)).*)?$", re.I)
SPELL_LIST = re.compile(r"^(?:cantrips?|\d(?:st|nd|rd|th)[- ]level|at will|\d+/(?:day|rest))\b[^.]{0,40}:", re.I)
SMALL = {"of", "the", "and", "a", "an", "or", "in", "to", "for", "with", "on", "at", "by"}


def shown(raw: str) -> str:
    """A title as a name: capitals only where a name has them, no rank before it."""
    t = re.sub(r"\s+", " ", raw).strip(" :.,-\u2013\u2014*")
    if t != t.upper() or not any(c.isalpha() for c in t):
        return t
    return " ".join(w if any(c.isdigit() for c in w) else w.lower() if i and w.lower() in SMALL
                    else "/".join("-".join(p.capitalize() for p in x.split("-")) for x in w.split("/")) for i, w in enumerate(t.split()))


def _titled(text):
    """Written as a title is, whatever its capitals were. Numbers and Roman numerals stay."""
    words = text.split()
    return " ".join(w if any(c.isdigit() for c in w) or re.fullmatch(r"\W*[IVX]{2,}\W*", w) else w.lower() if i and w.lower().strip(",") in SMALL
                    else re.sub(r"[a-z\u00df-\u00ff]+(?:'[a-z]+)*", lambda m: m.group()[0].upper() + m.group()[1:], w.lower()) for i, w in enumerate(words))


# --------------------------------------------------------------------------
# the whole document
# --------------------------------------------------------------------------


class Section:
    """A title and what stands under it. The first one of a file has no title."""

    def __init__(self, title="", rank=0.0, page=1, style=None):
        self.title, self.rank, self.page, self.style = title, rank, page, style
        self.printed = title       # with the level that with_levels takes off it
        self.last_page = page
        self.ends = page           # of its last line; last_page is also the page of the next title
        self.parts = []            # ("p", text) or ("table", rows)
        self.level = self.owner = None
        self.titled_owner = False  # its owner is a name: of more than one word, or a title in the book
        self.cut = False           # its title runs off the paper
        self.wide = False          # its level holds for the titles under it too
        self.run_in = False
        self.box = None            # the box its title stands in
        self.back = False          # it goes on with the page's text after a box
        self.kinds = []            # lines that say what it is: "Ranger Archetype"

    @property
    def text(self):
        return "\n\n".join(p if kind == "p" else markdown(p) for kind, p in self.parts)

    @property
    def prose(self):
        return " ".join(p for kind, p in self.parts if kind == "p")


def markdown(rows):
    width = max(len(r) for r in rows)
    if len(rows) > 1 and any(re.fullmatch(r"\W*\d[\d,.]*\s*[csegp]p\W*", c, re.I) for c in rows[0]):
        rows = [[""] * width, *rows]           # a row with a price is a ware: the line that named the columns is lost
    lines = ["| " + " | ".join([c.replace("|", "/") for c in r] + [""] * (width - len(r))) + " |" for r in rows]
    return "\n".join([lines[0], "|" + "---|" * width, *lines[1:]])


# The buyer's name or number, stamped on every page by the shop. It is nobody's
# to keep: it goes before anything else sees it.
BUYER = re.compile(r"\border\s*(?:#|no\b\.?|number|id)\s*:?\s*\w*\d{3,}|\b(?:licen[sc]ed|sold) to\b.{3,}|"
                   r"\b(?:purchased|downloaded|prepared|printed)\b[^.]{0,20}\b(?:by|for)\b.*(?:@|\d{4,})|\S+@\S+\.\w+.*\d{4,}", re.I)
# A web site's line on somebody else's pages.
SITE = re.compile(r"https?:|\bwww\.|\b[\w-]+\.(?:com|net|org|info|io|co)\b|\bweb ?site\b|\bscanned (?:by|with|using)\b|\bdownloaded from\b", re.I)
PAGE_NO = re.compile(r"[\W_]*(?:page\s*)?(?:\d{1,4}|[ivxl]{1,5})(?:\s*(?:/|of)\s*\d+)?[\W_]*", re.I)
READ_BY = re.compile(r"paper ?capture|clearscan|\bocr|tesseract|abbyy|finereader|omnipage|scansoft|readiris|hiddentext", re.I)


# A browser prints letters, and none of its pages is a scan.
FROM_WEB = re.compile(r"skia/pdf|chrom(?:e|ium)/|headlesschrome|firefox/|wkhtmltopdf|weasyprint|prince \d", re.I)


SHEET = re.compile(r"\b(?:character name|class|level|background|species|race|alignment|strength|dexterity|constitution|intelligence|wisdom|charisma|armor class|"
                   r"hit points?|speed|initiative|proficiency bonus|equipment|saving throws|features)\b", re.I)


# The line under a creature's name.
OF_CREATURE = re.compile(r"^(?:tiny|small|medium|large|huge|gargantuan)\b.{0,40}\b(?:aberration|beast|celestial|construct|dragon|elemental|fey|fiend|giant|humanoid|monstrosity|ooze|plant|undead)s?\b.{0,60}$", re.I)


def _key(ln):
    """One line that stands on many pages. Numbers that stand by themselves are the page's; the 5 of "5th" is a word's."""
    return (re.sub(r"\b\d+\b", "#", ln.text.lower()), round(ln.size))


def _mend(lines):
    """Put right what a reading program is known to get wrong, and nothing it may have right."""
    for ln, below in zip(lines, lines[1:]):
        # The small capitals of "Actions" are misread more than any other word: the attacks right under it say what it is.
        if re.fullmatch(r"A[ce][A-Za-z]{0,2} ?[a-zA-Z]{1,4}[sS]", ln.text) and ln.text.lower() not in ("actions", "across", "access", "acres", "actors", "actress") \
                and re.match(r"Mult\w{1,3}t\w{1,3}ck\b|.{3,50}\bA\w{3,5}k: .{0,40}\bto hit\b", below.text):
            ln.text, ln.runs, ln.cells = "Actions", [("Actions", ln.bold, ln.italic)], [("Actions", ln.x0, ln.x1)]
    is_open = False
    for ln in lines:
        runs = []
        for text, bold, italic in ln.runs:
            text = re.sub(r"\bleveL\b,?", "level,", text)
            text = re.sub(r"\bO(?= (?:hit points?|feet|damage)\b)", "0", text)
            text = re.sub(r"\b(\d{1,2}) (d\d{1,2})\b", r"\1\2", text)
            text = re.sub(r"(?<=\w) \.(?=\s|$)", ".", text)
            put = ""
            for ch in text:
                if ch == "}" and is_open:
                    ch = ")"
                is_open = True if ch == "(" else False if ch == ")" else is_open
                put += ch
            runs.append((put, bold, italic))
        ln.runs = runs
        if len(ln.cells) == 1:
            ln.text = re.sub(r"\s+", " ", "".join(r[0] for r in runs)).strip()
            ln.cells = [(ln.text, ln.x0, ln.x1)]


MAKER = re.compile(r"this document was (?:lovingly |proudly )?(?:made|created)\b", re.I)
SCORES = re.compile(r"\d{1,2}\s*\([+\u2212\u2013-]?\d+\)")
DIE_HEAD = re.compile(r"^1?d(4|6|8|10|12|20|100)(?=[A-Z\s])\s*(\D{2,})$")
ROW_NO = re.compile(r"^(\d{1,3})(?:\s*[-\u2013]\s*(\d{1,3}))?[.)]?\s+(\S.*)$")
NTH_FIRST = re.compile(r"^\d{1,2}(?:st|nd|rd|th)\s+(?!level\b)\S", re.I)
CONTENTS = re.compile(r"^(.*?[^\s.].*?)\s*(?:\.\s?){4,}\s*(\d+)?$")


# The line that says what a creature or an item is, and the small titles of a stat block: many
# pages may begin or end with one, and still it is no header.
OF_A_THING = re.compile(r"(?:Tiny|Small|Medium|Large|Huge|Gargantuan)(?: or (?:Tiny|Small|Medium|Large|Huge|Gargantuan))? [A-Za-z][\w ()]{2,40}, [\w ]{4,40}$"
                        r"|(?:Wondrous Item|Weapon|Armor|Potion|Ring|Rod|Staff|Wand|Scroll)(?: \([^)]*\))?, (?:Very Rare|Uncommon|Common|Rare|Legendary|Artifact|Rarity Varies)\b"
                        r"|(?:Legendary |Bonus )?Actions$|Reactions$|Traits$|(?:MOD\s+SAVE\s*)+$|(?:CR|Challenge(?: Rating)?) [\d/]+ \(|Legendary Action Uses:", re.I)


def _ground(pages):
    """Paper that is painted patch by patch behind the words, as some scans have it, is no box.

    One page cannot say it, for a box may fill a page. One tint under most lines of most pages can, and what stands in
    another tint or in a frame on that paper is still in its box."""
    full = [p for p in pages if len(p["lines"]) >= 12]
    most = Counter()
    for p in full:
        for light, n in Counter(x for ln in p["lines"] for x in set(ln.tints)).items():
            most[light] += n > 0.5 * len(p["lines"])
    light, n = most.most_common(1)[0] if most else (None, 0)
    # A book of large boxes has its headings and its story between them. On paper nearly every line stands.
    under = sum(any(abs(x - light) <= 0.015 for x in ln.tints) for p in full for ln in p["lines"]) if most else 0
    if n < 4 or n < 0.5 * len(full) or under < 0.8 * sum(len(p["lines"]) for p in full):
        return
    for p in pages:
        for ln in p["lines"]:
            if ln.box and ln.box[2] == "fill" and ln.tints and not any(abs(x - light) > 0.015 for x in ln.tints):
                ln.box = ln.frame


class Document:
    def __init__(self, pages: list[dict], name: str = "", title: str = "", made_by: str = ""):
        self.name, self.meta = name, title
        _ground(pages)
        _no_ornaments(pages)
        # A scan whose letters a program has read has a picture under its words.
        self._joined(pages)
        # Paper that a web page or a publisher lays under all pages is one picture.
        self._stamps(pages)
        full = [p for p in pages if p["own"] >= 250] or pages       # a web site's line on a scan is no reading of it
        paper = Counter(p["under"] for p in full if p.get("under"))
        shared = sum(n for n in paper.values() if n > 1)
        web = FROM_WEB.search(made_by) and (shared or len(paper) < 3)      # a different picture under each page is a scan, whoever saved it
        self.ocr = bool(READ_BY.search(made_by)) or (
            sum(paper.values()) > 0.6 * len(full) and any(p["own"] >= 100 for p in full)
            and shared < 0.5 * sum(paper.values()) and not web
            and sum(1 for p in full if p.get("set")) < 0.5 * len(full))
        if self.ocr:
            for p in pages:
                _mend(p["lines"])
        self.furniture, self.buyer, self.contents = [], set(), []
        self.count = len(pages)
        # A note that somebody seems to have written over the page stands in none of its paragraphs: it is kept by itself.
        self.notes = [ln for p in pages for ln in p["lines"] if ln.note]
        self.cut_columns = sorted({ln.page for ln in self.notes if ln.note == "cut"})
        for p in pages if self.notes else ():
            p["lines"] = [ln for ln in p["lines"] if not ln.note]
        self._pictures(pages)
        self.ocr = self.ocr and any(p["lines"] for p in pages)
        self.unread = [p["number"] for p in pages if p["picture"]]
        self.scanned = len(self.unread)
        self.garbled = [p["number"] for p in pages if p.get("garbled")]
        lost = [p for p in pages if p.get("lost") and not p.get("garbled")]
        self.lost = {"count": sum(p["lost"] for p in lost), "pages": [p["number"] for p in lost]}
        # A form that somebody filled in, with the names of a character sheet beside its boxes.
        named = {m.group().lower() for p in pages if p.get("typed", 0) > 5 for ln in p["lines"] for m in SHEET.finditer(ln.text)}
        self.form = len(named) > 3
        # Pages that could not be opened, or only in part, and letters nobody can read.
        self.broken = {what: [p["number"] for p in pages if p.get("broken") == what] for what in ("all", "part", "order")}
        out = [p for p in pages if p.get("leftOut", 0) >= 15]
        self.left_out = {"count": sum(p["leftOut"] for p in out), "pages": [p["number"] for p in out]}
        sizes = Counter()
        for p in pages:
            for ln in p["lines"] if not p.get("failed") else ():
                sizes[ln.size] += len(ln.text)
        self.body = sizes.most_common(1)[0][0] if sizes else 10.0
        for p in pages:
            for ln in p["lines"] if p.get("failed") else ():
                ln.size = self.body
        # A table's or a box's own type, if a little larger than the book's, is text still.
        # No title begins small, ends with a comma or a full stop, or has cells.
        words, count = Counter(), Counter()
        for p in pages:
            for ln in p["lines"]:
                if not ln.bold and not ln.caps:
                    count[ln.size] += 1
                    words[ln.size] += len(ln.cells) > 1 or ln.text[0].islower() or ln.text[-1] in ".,;"
        self.plain = {k for k, n in count.items() if n >= 20 and self.body < k < 1.35 * self.body and words[k] > 0.3 * n}
        self.plain_at = self._other_bodies(pages)
        self._even_capitals(pages)
        self.outline = next((p["outline"] for p in pages if p.get("outline")), [])
        self.use_contents = True         # pdf_chapters: one sign of several
        self.pages, self.prose = pages, set()
        lines = self._without_furniture(pages)
        self.lines = lines
        self._large_prose(lines)
        # A book that sets in the first line of its paragraphs says so itself
        # where one begins; a short line before is then only a short line.
        begun = Counter()
        for a, b in zip(lines, lines[1:]):
            if a.col == b.col and a.page == b.page and re.search(r"[.!?:)\"]$", a.text) and a.x0 <= a.left + 2 and a.right - a.x1 > 0.1 * (a.right - a.left) \
                    and b.gap < 1.5 * b.size and re.match(r"[A-Z]", b.text):
                begun["in" if 5 < b.x0 - b.left < 25 else "flush" if b.x0 < b.left + 2 else ""] += 1
        self.indents = begun["in"] >= 4 and begun["in"] > 2 * begun["flush"]
        steps = [ln.gap for ln in lines if 0 < ln.gap < 2.2 * self.body and abs(ln.size - self.body) < 1]
        self.step = median(steps) if steps else 1.2 * self.body
        # A part in larger type has its lines further apart. Their distances are told in those of the book, so that a paragraph is one there too.
        self.gap_scale = {}
        for size in set(self.plain_at.values()):
            there = {n for n, k in self.plain_at.items() if k == size}
            wide = [ln.gap for ln in lines if ln.page in there and ln.size == size and 0 < ln.gap < 2.2 * size]
            if len(wide) > 5 and median(wide) > 1.1 * self.step:
                self.gap_scale.update(dict.fromkeys(there, self.step / median(wide)))
        for ln in lines:
            ln.gap *= self.gap_scale.get(ln.page, 1.0)
        self.words = Counter(w.lower() for ln in lines for w in re.findall(r"[A-Za-z][A-Za-z'-]+", ln.text))
        # Does the book break its words between syllables, or only at hyphens they have anyway?
        halves = Counter()
        for a, b in zip(lines, lines[1:]):
            m, n = re.search(r"([A-Za-z']+)-$", a.text), re.match(r"[a-z']+", b.text)
            if m and n:
                whole, linked = self.words[(m.group(1) + n.group()).lower()], self.words[f"{m.group(1)}-{n.group()}".lower()]
                own = self.words[m.group(1).lower()] and self.words[n.group()] - 1 > 0
                halves["broken" if whole > linked or not (own or linked) else "own"] += 1
        self.breaks_words = halves["broken"] > 0.5 * halves["own"]
        self._asked_of_its_own(lines)
        said = re.search(r"\bv(?:ersion )?\s?(\d+(?:\.\d+)+)\b", " ".join([title, name, *self.furniture]), re.I)
        self.version = said.group(1) if said else None
        for ln in lines:                       # the large first letter of a chapter: a word of its own?
            if "\u2060" in ln.text:
                a, b = re.search(r"([AI])\u2060([\w']*)", ln.text).groups()
                put = " " if self.words[b.lower()] > self.words[(a + b).lower()] else ""
                ln.text = ln.text.replace("\u2060", put)
                ln.runs = [(t.replace("\u2060", put), *how) for t, *how in ln.runs]
                ln.cells = [(t.replace("\u2060", put), *at) for t, *at in ln.cells]
        # "M arsh Goods": a title whose large first letter stands so far off that it seems a word. The book writes the word whole elsewhere, and what is left of it alone hardly ever.
        whole = lambda t: re.sub(r"\b([A-Z]) ([a-z]{2,})\b", lambda m: m.group(1) + m.group(2) if self.words[(w := (m.group(1) + m.group(2)).lower())] >= max(2, self.words[m.group(2)]) and w[1:] not in SMALL else m.group(0), t)          # noqa: E731
        for ln in lines:
            if ln.size > 1.15 * self.body and (t := whole(ln.text)) != ln.text:
                ln.text = t
                ln.runs = [(whole(x), *how) for x, *how in ln.runs]
                ln.cells = [(whole(x), *at) for x, *at in ln.cells]
        self._small_capitals(lines)
        self.sections = self._sections(self._boxes_apart(lines))

    @staticmethod
    def _joined(pages):
        """Say which letters a shape without a code is, where the words of the book prove it, and leave LOST where they do not.

        "ac?on", "un?l" and "?mes" with the same shape in all three: it is "ti". A shape is told when it makes two or more words that everybody knows
        as one pair of letters, and as any other pair not half as many. It is then those letters in every word it stands in."""
        word = re.compile("[A-Za-z'\U000f0000-\U000ffffd]+")
        seen = {}
        for p in pages:
            for ln in p.get("lines") or ():
                if not UNTOLD.search(ln.text):
                    continue
                for w in word.findall(ln.text):
                    marks = UNTOLD.findall(w)
                    if len(marks) == 1 and len(w) > 2:
                        seen.setdefault(marks[0], set()).add(w.lower())
        told = {}
        for mark, words in seen.items():
            hits = sorted(((sum(w.replace(mark, pair) in KNOWN for w in words), pair) for pair in JOINED), reverse=True)
            if hits[0][0] >= 2 and hits[0][0] >= 2 * hits[1][0] + 1:
                told[mark] = hits[0][1]
        # What is left stands in too few words for that. The other shapes are told now, so the book's own words can say it: one pair makes a word of it, and no other does.
        def told_in(text):
            return UNTOLD.sub(lambda m: told.get(m.group(), m.group()), text)
        have = Counter(w.lower() for p in pages for ln in p.get("lines") or () for w in re.findall(r"[A-Za-z]{4,}", told_in(ln.text))) if len(told) < len(seen) else {}
        for mark, words in seen.items():
            if mark not in told:
                hits = sorted(((sum(1 for w in words if len(w) > 3 and ((x := w.replace(mark, pair)) in KNOWN or have.get(x))), pair) for pair in JOINED), reverse=True)
                if hits[0][0] and not hits[1][0] and hits[0][0] >= 0.5 * len(words):
                    told[mark] = hits[0][1]
        # Alone between a word and its last "s", and in no other place, it is the apostrophe.
        places = {}
        for p in pages:
            for ln in p.get("lines") or ():
                for m in UNTOLD.finditer(ln.text):
                    places.setdefault(m.group(), []).append(bool(re.match(r"[A-Za-z]{2}.s?(?![A-Za-z])", ln.text[max(0, m.start() - 2):m.end() + 2])) if m.start() > 1 else False)
        for mark, ok in places.items():
            if mark not in told and sum(ok) >= 3 and sum(ok) > 0.8 * len(ok):
                told[mark] = "'"
        inside = re.compile("(?<=[A-Za-z])[\U000f0000-\U000ffffd]|[\U000f0000-\U000ffffd](?=[A-Za-z])")

        def put(text, count=None):
            if not UNTOLD.search(text):
                return text
            def one(m):
                pair = told.get(m.group())
                if pair and count is not None:
                    count[0] += 1
                return pair or m.group()
            return UNTOLD.sub(LOST, inside.sub(one, text))

        for p in pages:
            mended = [0]
            for ln in p.get("lines") or ():
                if not UNTOLD.search(ln.text):
                    continue
                ln.text = put(ln.text, mended)
                ln.runs = [(put(t), *how) for t, *how in ln.runs]
                ln.cells = [(put(t), *at) for t, *at in ln.cells]
                for part in ln.parts or ():
                    if isinstance(part, dict) and "text" in part:
                        part["text"] = put(part["text"])
                        if "runs" in part:
                            part["runs"] = [(put(t), *how) for t, *how in part["runs"]]
            if mended[0]:
                p["lost"] = max(0, p.get("lost", 0) - mended[0])

    @staticmethod
    def _even_capitals(pages):
        """"KeEper oF tHe slUice": a face of small capitals, in which some letters were typed as large ones to look better.

        On the page all of them are capitals. The titles of one look are written as titles when many of them have a large letter
        after a small one; a single "McKay" among others says nothing."""
        styles = {}
        for p in pages:
            for ln in p["lines"]:
                if len(ln.cells) == 1 and not ln.grid and len(ln.text) < 80 and not ln.text.endswith((".", ",")) and re.search(r"[A-Za-z]{4}", ln.text):
                    styles.setdefault((ln.size, ln.bold), []).append(ln)
        for lines in styles.values():
            odd = {ln.text for ln in lines if re.search(r"[a-z][A-Z]", ln.text)}
            if len(odd) < 3 or sum(ln.text in odd for ln in lines) < 0.4 * len(lines):
                continue
            # A saying set in such a face is no title: there only the letters that stand inside words as large ones are made small.
            small = {c for ln in lines for c in re.findall(r"(?<=[a-z])[A-Z]", ln.text)}
            of_text = set()
            for i, ln in enumerate(lines):
                near = [x for x in lines[max(0, i - 2):i + 3] if (x.page, x.col) == (ln.page, ln.col) and abs(x.y - ln.y) < 3.2 * ln.size]
                if len(near) > 2 and any(re.search(r"[.,;!?]['\"]?$", x.text) or len(x.text) > 30 for x in near):
                    of_text.add(id(ln))
            for i, ln in enumerate(lines):
                if ln.text != ln.text.upper():
                    if id(ln) in of_text:
                        begins = not i or id(lines[i - 1]) not in of_text or re.search(r"[.!?]['\"]?$", lines[i - 1].text)
                        low = "".join(c.lower() if c in small else c for c in ln.text)
                        ln.text = re.sub((r"^\W*[a-z]|" if begins else "") + r"\bi\b|(?<=[.!?] )[a-z]", lambda m: m.group().upper(), low)
                    else:
                        ln.text = _titled(ln.text)
                    ln.runs, ln.cells = [(ln.text, ln.bold, ln.italic)], [(ln.text, ln.x0, ln.x1)]

    def _other_bodies(self, pages) -> dict:
        """{page: the size of its running words} where a part of the book is set larger than the rest: a foreword, or another book bound in at the end.

        Most letters of such a page are of that size, and its lines read like running words: they begin small or end with a full stop."""
        out = {}
        for p in pages:
            sizes, plain, count = Counter(), Counter(), Counter()
            for ln in p["lines"]:
                sizes[ln.size] += len(ln.text)
                if not ln.bold and not ln.caps:
                    count[ln.size] += 1
                    plain[ln.size] += len(ln.cells) > 1 or ln.text[0].islower() or ln.text[-1] in ".,;:"
            if not sizes:
                continue
            size, letters = sizes.most_common(1)[0]
            if self.body + 0.9 <= size < 2 * self.body and size not in self.plain and letters > 0.5 * sum(sizes.values()) and count[size] >= 8 and plain[size] > 0.5 * count[size]:
                out[p["number"]] = size
        return out

    # -- pages that are pictures --------------------------------------------

    @staticmethod
    def _stamps(pages):
        """What is printed on page after page over their pictures, and is no text of the pages: `stamp`, the numbers of those lines.

        The same line on most of them; or one that is different on each, at the same place and with a
        word that all of them have ("Lent to Ada, copy 7"). `own` is how many letters are left without them."""
        over = [p for p in pages if p["lines"] and (covered(p.get("pictures", ())) > 0.4 or p.get("curves", 0) > 300)]
        many = max(2, 0.5 * len(over))
        said = Counter(k for p in over for k in {_key(ln) for ln in p["lines"]})
        places = {}
        for p in over:
            if len(p["lines"]) < 4:
                for ln in p["lines"]:
                    if ln.size < 24 and ln.text.count(" ") > 1:
                        places.setdefault((round(ln.y / 3), round(ln.size)), []).append(ln)
        same = set()
        for lines in places.values():
            if len(lines) > max(2, 0.6 * len(over)):
                words = [set(re.findall(r"[a-z]{4,}", ln.text.lower())) for ln in lines]
                if set.intersection(*words):
                    same.update(map(id, lines))
        those = {id(p) for p in over}
        for p in pages:
            p["stamp"], p["own"] = set(), 0
            for n, ln in enumerate(p["lines"]):
                if SITE.search(ln.text) or BUYER.search(ln.text) or PAGE_NO.fullmatch(ln.text) or id(p) in those and (
                        said[_key(ln)] >= many and len(over) > 1 and (said[_key(ln)] > 2 or ln.margin or ln.size < 10.5) or id(ln) in same):
                    p["stamp"].add(n)
                else:
                    p["own"] += len(re.sub(r"\s", "", ln.text))

    def _pictures(self, pages):
        """Which pages are pictures, though a few letters stand on them.

        A web site prints its line on every page of a scan: such a page has nothing
        to read. A title over a picture is read, and the page is named (`titled`).
        A picture that lies under pages full of text is their paper, and no picture."""
        under = Counter()
        for p in pages:
            if p["own"] >= 250:
                under.update(dict.fromkeys((pic[0] for pic in p.get("pictures", ()) if pic[0]), 2 if p["own"] >= 600 else 1))
        paper = {which for which, n in under.items() if n > 1}
        if self.ocr:                           # its pictures are the pages themselves
            paper = set()
        self.titled = []
        for p in pages:
            if not p["lines"] or p["own"] >= 600:
                continue
            much = covered(p.get("pictures", ()), paper)
            drawn = p.get("curves", 0) > 300 and p["own"] < 100         # letters that were turned into drawings
            if much <= 0.4 and not drawn:
                continue
            left = [ln for n, ln in enumerate(p["lines"]) if n not in p["stamp"]]
            if not left:
                self.furniture += [ln.text for ln in p["lines"] if not BUYER.search(ln.text)]
                self.buyer.update(ln.text for ln in p["lines"] if BUYER.search(ln.text))
                p["lines"], p["picture"] = [], True
            elif (much > 0.7 or drawn or sum(len(ln.text) for ln in left) < 60) and not self.ocr and sum(len(ln.text) for ln in left) < 250:
                self.titled.append(p["number"])
        for p in pages:                        # an empty sheet of the book's own paper
            if p["picture"] and p.get("pictures") and paper and not covered(p["pictures"], paper):
                p["picture"] = False

    # -- headers, footers, page numbers, contents ---------------------------

    def _counted(self, pages):
        """The titles at the head of pages that differ in their number alone, "Room 1" and "Room 2": what _key makes of them.

        A running head has a number too, that of the page. Its words stay, and are more than one or two."""
        found = {}
        for n, p in enumerate(pages):
            for ln in p["lines"]:
                if ln.margin == "top" and len(ln.cells) == 1 and ln.size > self.body + 0.9 and re.search(r"\d", ln.text):
                    found.setdefault(_key(ln), []).append((n, tuple(map(int, re.findall(r"\d{1,9}", ln.text))), ln.text))
        out = set()
        for k, all_ in found.items():
            numbers = [x[1] for x in all_]
            page = any(len({x[1][i] - x[0] for x in all_}) == 1 for i in (0, -1)) if len({len(x) for x in numbers}) == 1 else False
            if len(set(numbers)) == len(numbers) and (not page or re.fullmatch(r"\W*(?:[^\W\d]+\W+){1,2}\d+\W*", all_[0][2])):
                out.add(k)
        return out

    def _outside(self, pages) -> set:
        """The lines that stand outside the frame the book's text keeps to, at one height on page after page: a page's own name, its number, a credit.

        Their words may be others on every page (the name of the thing on it), so they are told by their place alone. The frame is where running
        text stands: lines that follow one another closely. No column ends below it, so what does is none of the text."""
        def runs(p, step):
            """Is each line one of several that follow one another?"""
            lines = p["lines"]
            near = [a.col == b.col and 0 < b.y - a.y < step * min(a.size, b.size) for a, b in zip(lines, lines[1:])]
            return [(i > 0 and near[i - 1]) or (i < len(near) and near[i]) for i in range(len(lines))]
        tops, feet, lefts, rights, close = [], [], [], [], {}
        for p in pages:
            close[id(p)] = in_text = runs(p, 1.5)
            text = [ln for ln, yes in zip(p["lines"], in_text) if yes and (len(ln.text) > 25 or ln.grid)]
            if len(text) > 4:
                tops.append(min(ln.y - ln.size for ln in text) + p["height"])
                feet.append(max(ln.y for ln in text))
                lefts.append(min(ln.x0 for ln in text))
                rights.append(max(ln.x1 for ln in text))
        if len(feet) < 3:
            return set()
        k = len(feet) // 30                    # one page in thirty may be set in another way
        top, foot, left, right = sorted(tops)[k], sorted(feet)[-1 - k], sorted(lefts)[k], sorted(rights)[-1 - k]
        # "Reed Cloak" right over "Wondrous item, rare" is the name of what the page holds, though every page has one there.
        heads = set()
        for p in pages:
            for ln, below in zip(p["lines"], [*p["lines"][1:], None]):
                if FIRST_WORDS.match(ln.text):
                    heads.add(id(ln))
                elif below and below.col == ln.col and 0 < below.y - ln.y < 3.2 * max(ln.size, below.size) and FIRST_WORDS.match(below.text):
                    heads.add(id(ln))
        at, out = {}, set()
        for p in pages:
            for ln, near in zip(p["lines"], close[id(p)]):
                if near or ln.grid or id(ln) in heads:
                    continue
                words = len(ln.text.split())            # the first line of a paragraph may stand alone at a foot, and its last one at a head: they are sentences
                if words > 7 or words > 2 and re.search(r"[a-z][.!?]$", ln.text):
                    continue
                if ln.y - 0.5 * ln.size > foot:
                    at.setdefault(("foot", round(ln.size)), []).append((ln.y, p["number"], ln))
                elif ln.y + p["height"] < top and ln.size < 1.2 * self.body:
                    at.setdefault(("top", round(ln.size)), []).append((ln.y + p["height"], p["number"], ln))
                elif (ln.x1 < left or ln.x0 > right) and PAGE_NO.fullmatch(ln.text):
                    out.add(id(ln))
        for found in at.values():
            for y, _, ln in found:
                if len({n for other, n, _ in found if abs(other - y) < 2}) >= 3:
                    out.add(id(ln))
        return out

    def _large_prose(self, lines):
        """A saying or a story set larger than the running words is text all the same: lines alike that follow one another closely, and read like sentences."""
        i = 0
        while i < len(lines):
            j = i + 1
            while j < len(lines) and self._style(lines[j]) == self._style(lines[i]) and (lines[j].page, lines[j].col) == (lines[i].page, lines[i].col) \
                    and 0 < lines[j].y - lines[j - 1].y < 1.5 * lines[j].size and not lines[j].grid and len(lines[j].cells) == 1:
                j += 1
            run = lines[i:j]
            small = sum(x.text[0].islower() for x in run[1:])
            ends = sum(bool(re.search(r"[.,;!?]['\"]?$", x.text)) for x in run)
            if len(run) > 2 and small and ends or len(run) == 2 and small and re.search(r"\w\.['\"]?$", run[1].text) and len(run[0].text) > 30:
                self.prose.update(map(id, run))
            i = j

    def _named_again(self, lines) -> set:
        """The name of a thing, printed a second time on its page with nothing under it: beside its picture, or at the page's edge."""
        out, titles = set(), {}
        for i, ln in enumerate(lines):
            if self._rank(ln):
                name = ln.text
                for x in (None, *lines[i + 1:i + 3]):
                    if x is not None:
                        if self._style(x) != self._style(ln) or x.col != ln.col or x.page != ln.page:
                            break
                        name += " " + x.text
                    titles.setdefault((ln.page, _flat(name)), []).append((i, ln))
        bare = lambda t: re.sub(r"\d+$", "", t)                  # noqa: E731 - "Reed Cloak, +2" beside the picture, "Reed Cloak +1, +2, +3" over the text
        known = {}
        for (page, name), at in titles.items():
            known.setdefault(bare(name), set()).update(page + k for k in (-1, 0, 1))

        def told(name, page):
            """Beside a picture in capitals a name is set anew by hand, and a slip in it is none in the title."""
            return page in known.get(name, ()) or len(name) > 9 and any(page in on and abs(len(k) - len(name)) < 3 and SequenceMatcher(None, k, name).ratio() > 0.85 for k, on in known.items())
        i = 0
        while i < len(lines):
            ln = lines[i]
            # In small type, a good deal under the text's, no more is asked: the picture may stand on the page beside, and two names one over the other.
            if ln.size < 0.85 * self.body and len(ln.text) < 60 and not ln.grid and len(ln.cells) == 1:
                n = 0
                for j in range(i + 1, min(i + 4, len(lines) + 1)):
                    x = lines[j - 1]
                    if (x.page, x.col, x.size) != (ln.page, ln.col, ln.size):
                        break
                    name = bare(_flat(" ".join(x.text for x in lines[i:j])))
                    if len(name) > 3 and (ln.page in known.get(name, ()) or ln.caps and told(name, ln.page)):
                        n = j - i
                if n:
                    out.update(range(i, i + n))
                    i += n
                    continue
            j = i + 1
            before = lines[i - 1] if i else None
            apart = not before or (before.page, before.col) != (ln.page, ln.col) or not 0 < ln.y - before.y < 1.6 * max(ln.size, before.size) or abs(before.size - ln.size) > 0.9
            if apart and len(ln.text) < 60 and re.match(r"[\"'(]?[A-Z0-9]", ln.text) and ln.text[-1] not in ".,;:" and not ln.grid and len(ln.cells) == 1:
                while j < len(lines) and j - i < 3 and (lines[j].page, lines[j].col) == (ln.page, ln.col) and 0 < lines[j].y - lines[j - 1].y < 1.6 * ln.size and abs(lines[j].size - ln.size) < 0.6:
                    j += 1
                after = lines[j] if j < len(lines) else None
                if not after or (after.page, after.col) != (ln.page, ln.col) or not 0 < after.y - lines[j - 1].y < 1.8 * max(ln.size, after.size):
                    name = _flat(" ".join(x.text for x in lines[i:j]))
                    if len(name) > 3 and any(not i <= n < j and t.size > ln.size + 0.9 for n, t in titles.get((ln.page, name), ())):
                        out.update(range(i, j))
                        i = j
                        continue
            i += 1
        return out

    def _without_furniture(self, pages):
        key = _key
        outside = self._outside(pages)
        seen, on, elsewhere = Counter(), {}, set()
        for n, p in enumerate(pages):
            mine = {key(ln) for ln in p["lines"] if ln.margin}
            seen.update(mine)
            for k in mine:
                on.setdefault(k, []).append(n)
            elsewhere.update(key(ln) for ln in p["lines"] if not ln.margin)
        many = 2 if len(pages) <= 6 else 3
        counted = self._counted(pages)

        def ends_a_block(lines, i):
            """"11 (2d6 + 4) bludgeoning damage" ends a block in smaller type on many a page: two lines or more of the text run down to it, or a sentence goes on into it."""
            ln, k, joined = lines[i], i, 0
            while ln.margin == "foot" and k and lines[k - 1].col == ln.col and 0 < lines[k].y - lines[k - 1].y <= 1.5 * ln.size and abs(lines[k - 1].size - ln.size) < 0.6:
                k -= 1
                joined += not lines[k].margin
            return joined > 1 or joined == 1 and not re.search(r"[.!?]\W*$", lines[k].text)

        def runs_on(p, i):
            """Is this line, though many pages have it at their edge, a line of the text beside it?"""
            ln, lines = p["lines"][i], p["lines"]
            if OF_A_THING.match(ln.text) or key(ln) in counted and ln.size > self.body + 0.9:
                return True
            over, below = lines[i - 1] if i else None, lines[i + 1] if i + 1 < len(lines) else None
            over = over if over and over.col == ln.col and 0 < ln.y - over.y else None
            below = below if below and below.col == ln.col and 0 < below.y - ln.y else None
            if ln.grid:
                return True
            if ln.size > 1.25 * self.body or ln.bold and ln.margin == "top":
                # A title that many pages happen to begin with ("Oath Spells") stands right over its text.
                if ln.margin != "top" or seen[key(ln)] >= 0.2 * len(pages) or not below or below.y - ln.y >= 1.6 * ln.size:
                    return False
                # The name of a chapter stands over page after page, higher than any column begins.
                mine = on[key(ln)]
                follow = sum(1 for a, b in zip(mine, mine[1:]) if b - a < 3)
                level = any(abs(x.y - ln.y) < 0.6 * ln.size and abs(x.col - ln.col) >= 1 and seen[key(x)] < many for x in lines)
                return key(ln) in elsewhere or level or follow < 0.5 * (len(mine) - 1)
            if seen[key(ln)] >= 0.5 * len(pages):
                return False
            if abs(ln.size - self.body) > 0.6:
                return ends_a_block(lines, i)
            if ln.margin == "top" and re.match(r"[a-z]", ln.text):
                return True                        # the end of a sentence from the page before: no head begins so
            near = 1.4 * ln.size
            return bool(below and below.y - ln.y <= near and abs(below.size - ln.size) < 0.6
                        or over and ln.y - over.y <= near and abs(over.size - ln.size) < 0.6
                        or over and over.size > 1.25 * self.body and ln.y - over.y < 2 * over.size and ln.margin == "top" and seen[key(over)] < many)

        def of_creature(text):
            return OF_CREATURE.match(text) or pdf_blocks.kind_of(text)

        def names_a_creature(p, i):
            """"Reed Lurk CR 3" at the head of a page, right over "Large Monstrosity", or that line itself; its armour class; and "Combat Actions" right over an attack."""
            ln, below = p["lines"][i], p["lines"][i + 1] if i + 1 < len(p["lines"]) else None
            if not below or below.col != ln.col or not 0 < below.y - ln.y < 2.6 * ln.size:
                return False
            if pdf_blocks.AC_LINE.match(pdf_blocks.bare(ln.text)):
                return any(pdf_blocks.HP_LINE.match(pdf_blocks.bare(x.text)) for x in p["lines"][i + 1:i + 4])
            if pdf_blocks.head_of(ln.text):
                return any(pdf_blocks.ATTACK.search(x.text) for x in p["lines"][i + 1:i + 4])
            return bool(of_creature(below.text) or of_creature(ln.text) and any(x.col == ln.col and pdf_blocks.AC_LINE.match(pdf_blocks.bare(x.text)) for x in p["lines"][i + 1:i + 7]))

        def page_of_contents(p):
            """Dots with no number after them are a line of the contents only among such lines."""
            if "dots" not in p:
                dotted = [CONTENTS.match(x.text) for x in p["lines"]]
                numbers = sum(1 for x, m in zip(p["lines"], dotted) if m and m.group(2) or not m and re.fullmatch(r"\d{1,4}", x.text) and not x.margin)
                p["dots"] = sum(map(bool, dotted)) > 3 and numbers >= 0.5 * sum(map(bool, dotted))
            return p["dots"]
        out, made = [], None
        for p in pages:
            for i, ln in enumerate(p["lines"]):
                t = ln.text
                # The word of thanks a book's maker sets under it.
                if MAKER.match(t):
                    made = ln
                if made and made.page == ln.page and made.col == ln.col and 0 <= ln.y - made.y < 9 * ln.size and not (ln is not made and self._rank(ln)):
                    continue
                if (ln.margin or ln.size < 0.85 * self.body) and BUYER.search(t) and len(t) < 160:
                    self.buyer.add(t)
                    continue
                if ln.grid:
                    out.append(ln)
                    continue
                if id(ln) in outside and not names_a_creature(p, i):
                    self.furniture.append(t)
                    continue
                if ln.margin and not (ln.margin == "top" and names_a_creature(p, i)) and (seen[key(ln)] >= many and not runs_on(p, i)
                                  or PAGE_NO.fullmatch(t)
                                  or (ln.size <= self.body and re.search(r"^\d+\s*\||\|\s*\d+$", t))
                                  or (ln.size < 0.95 * self.body and re.search(r"^\d+\s|\s\d+$", t) and not ends_a_block(p["lines"], i))
                                  or (ln.margin == "foot" and ln.size < 0.88 * self.body and ln.gap != 0
                                      and ln.gap > 1.3 * ln.size and not ends_a_block(p["lines"], i))):
                    self.furniture.append(t)
                    continue
                listed = CONTENTS.match(t)
                if listed and (listed.group(2) or page_of_contents(p)):         # a line of the contents
                    no = listed.group(2) or next((x.text for x in p["lines"] if re.fullmatch(r"\d{1,4}", x.text) and x.x0 > ln.x0
                                                  and abs(x.y - ln.y) < 0.6 * ln.size and x.x0 - ln.x1 < 60), None)
                    self.contents.append({"title": listed.group(1).strip(" ."), "page": int(no) if no else None,
                                          "x0": ln.x0, "col": ln.col, "size": ln.size, "bold": ln.bold})
                    continue
                if ln.margin and re.search(r"homebrewery|gm ?binder|^https?://|©|\ball rights reserved", t, re.I):
                    continue
                out.append(ln)
        again = self._named_again(out)
        if again:
            self.furniture += [out[i].text for i in sorted(again)]
            out = [ln for i, ln in enumerate(out) if i not in again]
        edges = {}
        for ln in out:
            lo, hi = edges.get((ln.page, ln.col), (ln.x0, ln.x1))
            edges[ln.page, ln.col] = min(lo, ln.x0), max(hi, ln.x1)
        for ln in out:
            ln.left, ln.right = edges[ln.page, ln.col]
        return out

    def _small_capitals(self, lines):
        """The small capitals of an old font are small letters in the file: "t3. mill loft", large and by itself over its text, is a title and is written like one."""
        for i, ln in enumerate(lines[:-1]):
            to, last, t = lines[i + 1], lines[i - 1] if i else None, ln.text
            if t and t[0].islower() and ln.size > 1.25 * self.body and ln.size not in self.plain and not ln.grid and len(ln.cells) == 1 and len(t) < 50 and len(t.split()) < 7 \
                    and t[-1] not in ".,;:-" and id(ln) not in self.prose and to.size < 0.85 * ln.size and to.col == ln.col and 0 < to.y - ln.y < 2.6 * ln.size \
                    and (not last or last.size < 0.85 * ln.size and (last.col != ln.col or re.search(r"[.!?:)\"'\u201d]$", last.text))):
                t = _titled(t)
                ln.text = t[0].upper() + t[1:]
                ln.cells, ln.runs = [(ln.text, ln.x0, ln.x1)], [(ln.text, ln.bold, ln.italic)]

    def _asked_of_its_own(self, lines):
        """"Prerequisite: 6th-level Marsh Oath feature" is the line of a level where a title before it names the Marsh Oath, and that is no class. Then the first word goes."""
        said = {}

        def chosen(i):
            """Does the title over these say that one chooses among them? "When you gain a trick, you choose one of these options"."""
            name = next((k for k in range(i - 1, -1, -1) if self._rank(lines[k])), None)
            over = next((k for k in range(name - 1, -1, -1) if self._rank(lines[k]) and lines[k].size > lines[name].size), None) if name else None
            if over is None:
                return False
            to = next(k for k in range(over + 1, len(lines)) if self._rank(lines[k]) and lines[k].size < lines[over].size)
            return bool(CHOSEN.search(" ".join(x.text for x in lines[over + 1:to])))

        for i, ln in enumerate(lines):
            first = ASKED.match(ln.text) if len(ln.cells) == 1 and i else None
            m = MARK.match(ln.text[first.end():]) if first else None
            if not m or not m.group(3):
                continue
            name = re.sub(r"^the ", "", m.group(3).strip().lower())
            if name not in said:
                # Only of a class one speaks by its levels: "your warlock level".
                of_class = name in CLASSES or name in ("class", "subclass") or any(re.search(rf"\b{re.escape(name)} levels?\b", x.text, re.I) for x in lines)
                over = [k for k, x in enumerate(lines) if len(x.text) < 60 and x.size > ln.size and x.text[-1] not in ".,;"
                        and (_flat(name) in _flat(x.text) or k + 1 < len(lines) and lines[k + 1].size == x.size and _flat(name) == _flat(f"{x.text} {lines[k + 1].text}"))]
                said[name] = [] if of_class else over
            if not any(k < i for k in said[name]) or chosen(i):
                continue
            ln.text = ln.text[first.end():].rstrip(")")
            ln.cells = [(ln.text, ln.x0, ln.x1)]
            ln.runs = [(ln.text, ln.bold, ln.italic)]

    def _boxes_apart(self, lines):
        """A box between two lines of a feature stands after them, so that the text goes on over it."""
        out, i = [], 0
        while i < len(lines):
            j = i + 1
            if lines[i].box:
                while j < len(lines) and lines[j].box == lines[i].box:
                    j += 1
                k = j
                while k < len(lines) and not lines[k].box and not self._rank(lines[k]) and not lines[k].grid and not MARK.match(lines[k].text):
                    k += 1
                last = out[-1] if out else None
                open_end = last and not re.search(r"[.!?:]$", last.text)
                if last and last.box is None and k > j and j - i > 1 and (open_end or any(self._rank(x) for x in lines[i:j])):
                    if open_end and (lines[j].page, lines[j].col) == (last.page, last.col):
                        lines[j].gap = self.step
                    out += lines[j:k] + lines[i:j]
                    i = k
                    continue
            out += lines[i:j]
            i = j
        return out

    # -- titles -------------------------------------------------------------

    def _with_condition(self, lines, i):
        """A name in bold with "(Prerequisite: ...)" after it in plain letters -> (name, condition, lines it takes)."""
        ln = lines[i]
        if len(ln.cells) > 1 or ln.bold or ln.grid:
            return None
        text, n = ln.text, 1
        while text.count("(") > text.count(")") and n < 3 and i + n < len(lines) and lines[i + n].col == ln.col and 0 < lines[i + n].gap < 1.45 * ln.size:
            text += " " + lines[i + n].text
            n += 1
        m = re.fullmatch(r"([A-Z][^()]{2,60}?)\s*(\((?:pre-?re\w*|requires?|requirements?)\b[^()]*\))[.:]?(?:\s+([A-Z].*))?", text, re.I)
        lead = "".join(t for t, bold, _ in ln.runs if bold).strip(" (")
        return (m.group(1), m.group(2)[1:-1], n, m.group(3)) if m and lead and _flat(m.group(1)) == _flat(lead) else None

    def _title_condition(self, title):
        """("Ember Hand", "Prerequisite: ...") out of a title that says both."""
        m = re.fullmatch(r"([A-Z][^()]{2,60}?)\s*\(((?:pre-?re\w*|requires?|requirements?)\b[^()]*)\)", title, re.I)
        return m.groups() if m else (title, None)

    def _rank(self, ln) -> float:
        """How much a line stands out. 0 is a line of plain text."""
        t = ln.text
        if id(ln) in self.prose:
            return 0.0
        if ln.grid or len(ln.cells) > 1 or len(t) > 80 or len(t.split()) > 11 or len(t) < 3 or BULLET.match(t):
            return 0.0
        if LOST in t and not t.strip(LOST + " "):
            t = t.replace(LOST, "X")                   # a title whose letters nobody can tell is a title
        if not re.match(r"^[\"'(]?[A-Z0-9\u00c0-\u00de]", t) or not any(c.isalpha() for c in t):
            return 0.0
        if t.endswith((".", ",", ";")) and not re.search(r"\bfeature\.$", t) and not (t[-1] == "," and ln.size > 1.3 * self.body):
            return 0.0
        larger = ln.size - self.body
        if ln.size in self.plain or self.plain_at.get(ln.page) == ln.size:
            larger = 0.0
        if larger < 0.9 and not (ln.bold or ln.caps) or ln.size < 0.85 * self.body:
            return 0.0
        return ln.size + (0.4 if ln.bold else 0) + (0.2 if ln.caps else 0)

    def _sections(self, lines):
        ranks = [self._rank(ln) for ln in lines]
        for i, ln in enumerate(lines):             # the title of a side box may end with a full stop
            if ln.box and not ranks[i] and ln.bold and ln.size > self.body + 1.5 and re.search(r"[a-z]\.$", ln.text) and (not i or lines[i - 1].box != ln.box):
                ln.text = ln.text[:-1]
                ranks[i] = self._rank(ln)
                ln.text += "."
        self._over_things(lines, ranks)
        self._over_levels(lines, ranks)
        for i, ln in enumerate(lines[:-1]):        # the first line of a paragraph in bold, that goes on in plain letters: "The balance of the old weir is a thing" / "that few can hold"
            to = lines[i + 1]
            if ranks[i] and not ranks[i + 1] and ln.size <= self.body + 0.6 and abs(to.size - ln.size) < 0.6 and to.text[0].islower() and (to.page, to.col) == (ln.page, ln.col) \
                    and 0 < to.y - ln.y < 1.4 * ln.size and len(ln.text.split()) > 4 and not re.search(r"[.:!?]$", ln.text) and not self._fits(ln, to):
                ranks[i] = 0.0
        # Four lines alike, one under the other, are a paragraph in bold.
        i = 0
        while i < len(lines):
            j = i
            while j + 1 < len(lines) and ranks[i] and ranks[j + 1] == ranks[i] and lines[j + 1].size < 1.5 * self.body:
                j += 1
            if j - i >= 3 and all(ln.x1 - ln.x0 > 0.5 * (ln.right - ln.left) for ln in lines[i:j]):
                ranks[i:j + 1] = [0.0] * (j + 1 - i)
            i = j + 1
        if sum(1 for r in ranks if r) < 2 and not any(r[1] for ln in lines for r in ln.runs):
            ranks = [self._by_shape(lines, i) for i in range(len(lines))]

        out = [Section()]
        i = 0
        while i < len(lines):
            ln, rank = lines[i], ranks[i]
            sec = out[-1]
            named = self._with_condition(lines, i)
            if named:
                new = Section(named[0], ln.size + 0.4, ln.page, (round(ln.size * 2) / 2, True, ln.caps))
                new.box, new.last_page = ln.box, lines[i + named[2] - 1].page
                new.parts.append(("p", named[1]))
                out.append(new)
                i += named[2]
                if named[3]:                       # the text goes on in the same line
                    i -= 1
                    lines[i].text, lines[i].cells, lines[i].runs = named[3], [(named[3], lines[i].x0, lines[i].x1)], [(named[3], False, False)]
                    ranks[i] = 0
                continue
            if rank and self._heads_table(lines, i):
                rank = 0
            sec.last_page = max(sec.last_page, ln.page)
            if not rank:
                sec.ends = max(sec.ends, ln.page)
            # The level at the right end of a title's own line.
            at_end = MARK_ALONE.match(ln.cells[1][0]) if len(ln.cells) == 2 and (ln.bold or ln.size > self.body) else None
            if at_end:
                ln.cells, ln.text = ln.cells[:1], ln.cells[0][0]
                new = Section(ln.text, self._rank(ln) or ln.size + 0.4, ln.page, self._style(ln))
                new.level = level_from(at_end)
                new.box = ln.box
                out.append(new)
                i += 1
                continue
            mark = MARK.match(ln.text) or (MARK_ALONE.match(ln.text) if len(ln.cells) == 1 else None)
            # "1st-Level" over a list of names is a title, and no feature's level.
            if mark and not self._in_table(lines, i) and not (rank and mark.re is MARK_ALONE and (ln.col % 1 or self._over_names(lines, i))):
                level = level_from(mark)
                owner = (mark.group(3) if mark.re is MARK else None)
                fresh = sec.title and not sec.parts and sec.level is None
                if fresh and sec.rank >= rank:
                    sec.level, sec.owner = level, owner
                else:                              # it stands over its title, or over several
                    new = Section("", rank, ln.page, self._style(ln))
                    new.level, new.owner, new.wide = level, owner, True
                    out.append(new)
                i += 1
                continue
            if rank:
                title = ln.text
                while (i + 1 < len(lines) and (ranks[i + 1] == rank or self._style(lines[i + 1]) == self._style(ln))
                       and len(lines[i + 1].cells) == 1 and lines[i + 1].page == ln.page
                       and lines[i + 1].col == ln.col and 0 < lines[i + 1].gap <= (1.9 if ln.text.endswith(":") and WHAT_IT_IS.match(lines[i + 1].text) else 1.45) * ln.size
                       and len(title) + len(lines[i + 1].text) < 90 and self._runs_on(lines[i], lines[i + 1])):
                    i += 1
                    title += " " + lines[i].text
                title, condition = self._title_condition(title)
                new = Section(title, rank, ln.page, self._style(ln))
                new.box, new.cut = ln.box, ln.cut
                if condition:
                    new.parts.append(("p", condition))
                out.append(new)
                i += 1
                continue
            # What stands in no box is none of the box before it, once that box has said its last sentence: it goes on where the page's own text was.
            if sec.box and sec.title and not ln.box and i and lines[i - 1].box == sec.box and not ranks[i - 1] and re.search(r"[.!?)\"'\u201d|]$", lines[i - 1].text) \
                    and (re.match(r"[\"'(\u201c]?[A-Z\u2022]", ln.text) or re.search(r"[\w,-]$", next((x.text for x in reversed(lines[max(0, i - 80):i]) if not x.box), "."))) and sum(x.box == sec.box for x in lines[max(0, i - 4):i]) > 2:
                sec = Section("", 0.0, ln.page)
                sec.back = True
                out.append(sec)
            rows, after = self._table(lines, i)
            if rows:
                before = sec.parts[-1] if sec.parts else ("", None)
                if before[0] == "table" and before[1][0] == rows[0] and any(rows[0]):
                    sec.parts[-1] = ("table", before[1] + rows[1:])       # it goes on beside itself
                else:
                    sec.parts.append(("table", rows))
                sec.last_page = max(sec.last_page, lines[after - 1].page)
                i = after
                continue
            i = self._paragraph(lines, ranks, i, out)
        # A word cut at the end of a line inside a cell, or where a box begins, is made whole as in running text.
        for sec in out:
            sec.parts = [(k, self._whole(p) if k == "p" else [[self._whole(c) for c in row] for row in p]) for k, p in sec.parts]
        kept, home = [], None
        for sec in out:
            if sec.back and home is not None and sec.page - home.last_page <= 1:
                home.parts += sec.parts
                home.last_page, home.ends = max(home.last_page, sec.last_page), max(home.ends, sec.ends)
                continue
            if sec.title and not sec.run_in:
                home = None if sec.box else sec
            elif sec.title and home is not None:
                home = sec if not sec.box else home
            kept.append(sec)
        return [s for s in kept if s.title or s.parts or s.level]

    def _whole(self, text):
        """"pierc- ing" -> "piercing". "2nd- and 3rd-level" stays."""
        first, *rest = re.split(r"(?<=[a-z]{2}-) (?!(?:and|or|to|nor|but|through)\b)(?=[a-z])", text)
        for part in rest:
            first = self._join(first, part)
        return first

    def _over_things(self, lines, ranks):
        """The line that says what an item is ("Wondrous item, rare") is no title, however bold. What stands over it is one, however plain: no item has its kind without its name."""
        for i, ln in enumerate(lines):
            if not THING_LINE.match(ln.text) or ln.grid or len(ln.cells) > 1:
                continue
            over, first = lines[i - 1] if i else None, lines[i - 2] if i > 1 else None
            near = over and (over.page, over.col) == (ln.page, ln.col) and 0 < ln.y - over.y < 2.6 * max(ln.size, over.size)
            if not near or over.grid or len(over.cells) > 1:
                continue
            if not ranks[i - 1]:
                t = over.text
                begins = not first or (first.page, first.col) != (over.page, over.col) or self._style(first) != self._style(over) or over.y - first.y > 1.35 * over.size or re.search(r"[.!?)]$", first.text)
                if len(t) > 60 or len(t.split()) > 9 or not re.match(r"[\"'(]?[A-Z0-9]", t) or t[-1] in ".,;:!?" or not begins or BULLET.match(t) or THING_LINE.match(t):
                    continue
                ranks[i - 1] = over.size + (0.4 if over.bold else 0.3)
            ranks[i], text, j = 0.0, ln.text, i + 1
            while text.count("(") > text.count(")") and j < min(len(lines), i + 3) and self._style(lines[j]) == self._style(ln) and lines[j].col == ln.col:
                ranks[j], text = 0.0, text + " " + lines[j].text
                j += 1

    def _over_levels(self, lines, ranks):
        """"6th-level Marsh Oath feature" stands right under the feature's name, as the game's own books have it: the short line over it is that name, however plain or small it is.

        A book that prints the names of six features so prints its other titles of that rank so too: the heading of a list, the next part."""
        so, short = {}, lambda t: len(t) < 61 and len(t.split()) < 10 and re.match(r"[\"'(]?[^\W_]", t) and t[-1] not in ".,;:" and not BULLET.match(t) and not MARK.match(t)          # noqa: E731
        for i in range(len(lines) - 1, 1, -1):     # "Channel Divinity:" over "Tide of Reeds" is one name of two lines
            a, b, ln = lines[i - 2:i + 1]
            if a.text.endswith(":") and (m := MARK.match(ln.text)) and m.group(3) and self._style(a) == self._style(b) and (a.page, a.col) == (b.page, b.col) == (ln.page, ln.col) \
                    and 0 < b.y - a.y < 2.6 * b.size and 0 < ln.y - b.y < 2.6 * b.size and short(a.text[:-1]) and short(b.text) and not a.grid and not b.grid:
                t = f"{a.text} {b.text}"
                b.text, b.cells, b.runs = t, [(t, b.x0, b.x1)], [(t, b.bold, b.italic)]
                ranks[i - 1] = max(ranks[i - 2:i])
                del lines[i - 2], ranks[i - 2]
        for i, ln in enumerate(lines):
            m = MARK.match(ln.text) if i and not ln.grid and len(ln.cells) == 1 else None
            over = lines[i - 1] if m else None
            if not over or ranks[i - 1] or not m.group(3) or (over.page, over.col) != (ln.page, ln.col) or not 0 < ln.y - over.y < 2.6 * max(ln.size, over.size) or over.grid or len(over.cells) > 1:
                continue
            t, first = over.text, lines[i - 2] if i > 1 else None
            begins = not first or (first.page, first.col) != (over.page, over.col) or self._style(first) != self._style(over) or over.y - first.y > 1.35 * over.size or re.search(r"[.!?)]$", first.text)
            if not short(t) or not begins:
                continue
            # Small capitals of an old font come off the page in mixed letters: "pulse Of the fEn".
            if t[0].islower() or re.search(r"\b[a-z]+[A-Z]|\b[A-Z]{2,}[a-z]", t):
                t = _titled(t)
                over.text, over.cells, over.runs = t, [(t, over.x0, over.x1)], [(t, over.bold, over.italic)]
            ranks[i - 1], ranks[i] = over.size + (0.4 if over.bold else 0) + (0.2 if over.caps else 0), 0.0
            so[self._style(over)] = so.get(self._style(over), 0) + 1
        so = {k for k, n in so.items() if n > 5 and k[0] > self.body + 0.7}
        for i, ln in enumerate(lines[:-1] if so else ()):
            if ranks[i] or self._style(ln) not in so or ln.grid or len(ln.cells) > 1 or not short(ln.text) or not ln.text[0].isupper():
                continue
            near = [o for o in (lines[i - 1] if i else None, lines[i + 1]) if o and (o.page, o.col) == (ln.page, ln.col)]
            if not any(self._style(o) == self._style(ln) for o in near) and all(o.y > ln.y or ln.y - o.y > 1.35 * ln.size for o in near):
                ranks[i] = ln.size + (0.4 if ln.bold else 0) + (0.2 if ln.caps else 0)

    def _style(self, ln):
        return (round(ln.size * 2) / 2, ln.bold, ln.caps)

    def _over_names(self, lines, i):
        """Do names follow line i, one under the other with nothing between them? So stand the spells of a level in a class's list."""
        mine = lines[i + 1:i + 4]
        return len(mine) == 3 and all(x.page == lines[i].page and x.col == lines[i].col and self._style(x) == self._style(mine[0]) and len(x.text) < 45 and len(x.text.split()) < 7
                                      and re.match(r"[A-Z]", x.text) and x.text[-1] not in ".,:;!?" and not MARK_ALONE.match(x.text) for x in mine) \
            and all(0 < b.y - a.y < 1.7 * b.size for a, b in zip(mine, mine[1:]))

    def _runs_on(self, a, b):
        """A title too long for its column goes on in the next line."""
        if b.text[0].islower() and not MARK.match(b.text) and self._style(a) == self._style(b) and a.size > self.body + 0.9:
            return True                            # "Paladin Oath" over "of the Marsh"
        if a.text.endswith(":") and WHAT_IT_IS.match(b.text):
            return True                            # "Reed Reader:" over "A Sorcerer Subclass"
        if TITLE_FIRST.match(b.text) or MARK.match(b.text) or GENERIC.match(a.text) or GENERIC.match(b.text):
            return False
        return not self._fits(a, b) or b.text[0].islower() or a.text.split()[-1].lower() in SMALL or a.text.endswith("-")

    @staticmethod
    def _fits(a, b):
        """Would the first word of b have had room at the end of a?"""
        per = (a.x1 - a.x0) / max(1, len(a.text))
        return a.right - a.x1 > 1.3 * per * (len(b.text.split()[0]) + 1)

    def _by_shape(self, lines, i):
        """A file of one plain type: a short line of capitals over a paragraph."""
        ln = lines[i]
        t = ln.text
        words = t.split()
        if (len(ln.cells) > 1 or not 1 <= len(words) <= 8 or len(t) > 60 or t.endswith((".", ",", ";"))
                or not re.match(r"^[A-Z0-9]", t) or BULLET.match(t)):
            return 0.0
        named = [w for w in words if w.lower() not in SMALL]
        if not named or sum(1 for w in named if w[0].isupper() or w[0].isdigit()) < 0.8 * len(named):
            return 0.0
        # The end of a paragraph can look like this too, but goes on from a full line.
        before = lines[i - 1] if i else None
        if before and before.x1 > before.left + 0.85 * (before.right - before.left) and ln.gap <= 1.2 * self.step:
            return 0.0
        return ln.size + (0.2 if ln.caps else 0)

    # -- tables and paragraphs ------------------------------------------------

    def _in_table(self, lines, i):
        return bool(lines[i].grid) or len(lines[i].cells) > 1 or (i and len(lines[i - 1].cells) > 1 and lines[i].x0 > lines[i - 1].x0 + 3)

    def _table(self, lines, i):
        """Rows from line i on, and the line after them; none when it is no table."""
        if lines[i].grid:
            return self._drawn_table(lines, i)
        names = lines[i].text.split()
        if len(names) > 2 and set(names) <= {"STR", "DEX", "CON", "INT", "WIS", "CHA"} and i + 1 < len(lines) and lines[i + 1].col == lines[i].col \
                and len(SCORES.findall(lines[i + 1].text)) == len(names) and not SCORES.sub("", lines[i + 1].text).strip():
            return [names, SCORES.findall(lines[i + 1].text)], i + 2
        dice = self._die_table(lines, i)
        if dice:
            return dice
        page, col = lines[i].page, lines[i].col
        end = i
        rows = []
        starts = []
        while end < len(lines) and lines[end].page == page and lines[end].col == col:
            ln = lines[end]
            cells = ln.cells
            if len(cells) == 1:
                m = re.match(r"^(\d{1,2}(?:st|nd|rd|th)?(?:\s*[-\u2013]\s*\d+)?)\s+(\S.*)$", ln.text)
                near = [x for x in lines[max(0, end - 1):end + 2] if x is not ln and x.col == ln.col and NTH_FIRST.match(x.text)]
                if m and re.search(r"\d(?:st|nd|rd|th)$", m.group(1)) and not re.match(r"[-\s]*level\b", m.group(2), re.I) \
                        and (near or m.group(2)[0].isupper()):
                    cells = [(m.group(1), ln.x0, ln.x0 + 1), (m.group(2), ln.x0 + 20, ln.x1)]
                elif rows and len(rows) > 1 and starts and ln.x0 > starts[0] + 8 and min(abs(ln.x0 - s) for s in starts[1:]) < 8 \
                        and ln.gap < 1.6 * self.step:
                    at = min(range(len(starts)), key=lambda k: abs(ln.x0 - starts[k]))
                    if at < len(rows[-1]):
                        rows[-1][at] += " " + ln.text
                    end += 1
                    continue
                elif not rows and re.match(r"^(?:[\w ]{0,20}\s)?level\s+(?:spells?|features?)$", ln.text, re.I):
                    head = re.match(r"^(.*level)\s+(.*)$", ln.text, re.I)
                    cells = [(head.group(1), ln.x0, ln.x0 + 1), (head.group(2), ln.x0 + 20, ln.x1)]
                elif rows and self._over_rows(lines, end, starts):
                    rows.append([ln.text] + [""] * (len(starts) - 1))
                    end += 1
                    continue
                else:
                    break
            if rows and starts and len(cells) != len(starts) and len(cells) < len(starts):
                row = [""] * len(starts)
                for text, x0, x1 in cells:
                    at = min(range(len(starts)), key=lambda k: abs(x0 - starts[k]))
                    row[at] = f"{row[at]} {text}".strip()
                if not row[0] and rows:
                    rows[-1] = [f"{a} {b}".strip() for a, b in zip(rows[-1], row)]
                else:
                    rows.append(row)
            else:
                rows.append([c[0] for c in cells])
                if len(cells) > len(starts) or len(rows) == 2:
                    starts = [c[1] for c in cells]
            end += 1
        return (rows, end) if len(rows) >= 2 else (None, i)

    @staticmethod
    def _over_rows(lines, i, starts):
        """"Light Coats (a minute to put on)", alone in its row: the rows under it are of that kind, and of the same table."""
        ln, after = lines[i], lines[i + 1] if i + 1 < len(lines) else None
        return bool(len(starts) > 2 and after and (after.page, after.col) == (ln.page, ln.col) and len(after.cells) >= max(3, len(starts) - 1)
                    and abs(ln.x0 - starts[0]) < 6 and abs(after.cells[0][1] - starts[0]) < 14 and abs(ln.size - after.size) < 0.3 and abs(ln.size - lines[i - 1].size) < 0.3
                    and 0 < ln.gap < 1.9 * ln.size and 0 < after.gap < 1.9 * ln.size and after.cells[0][0][:1].isalpha() and not ln.text.endswith((".", ":", ",")) and len(ln.text) < 70)

    @staticmethod
    def _heads_table(lines, i):
        """"Cleric Level Spells" or "d6 Gift" over the rows of a table is its heading, however bold."""
        ln = lines[i]
        after = lines[i + 1] if i + 1 < len(lines) else None
        if ln.grid or not after or after.grid or (after.page, after.col) != (ln.page, ln.col):
            return False
        return bool(re.match(r"^[\w ]{0,20}\blevel\s+(?:spells?|features?)$", ln.text, re.I) and NTH_FIRST.match(after.text)
                    or DIE_HEAD.match(ln.text) and re.match(r"^0?1\b", after.text))

    def _die_table(self, lines, i):
        """"d6 Gift", and under it rows that begin with 1, 2, 3 or 01-10: (rows, the line after them).

        The number may stand beside the middle line of its row, so a row is what stands
        together: the space between two rows is wider than that between two lines."""
        head = DIE_HEAD.match(lines[i].text)
        if not head or len(lines[i].text) > 60 or len(lines[i].cells) > 2:
            return None
        blocks, at, last = [], i + 1, lines[i]
        while at < len(lines) and (lines[at].page, lines[at].col) == (last.page, last.col) and not lines[at].grid and lines[at].size < last.size + 1.5 \
                and 0 < lines[at].gap < 2.6 * last.size and not (lines[at].bold and blocks):
            if not blocks or lines[at].gap > 1.3 * lines[at].size or (ROW_NO.match(lines[at].text) and lines[at].cells[0][1] <= lines[i].x0 + 8 and any(
                    ROW_NO.match(x.text) for x in blocks[-1])):
                blocks.append([])
            blocks[-1].append(lines[at])
            last = lines[at]
            at += 1
        rows, n, used = [[f"d{head.group(1)}", head.group(2).strip()]], 1, i + 1
        for block in blocks:
            text, no = [], None
            for ln in block:
                m = ROW_NO.match(ln.text)
                if m and no is None and int(m.group(1)) == n:
                    no, rest = m, m.group(3)
                    text.append(rest)
                else:
                    text.append(ln.text)
            if no is None:
                break
            n = (int(no.group(2)) or 100 if no.group(2) else n) + 1
            whole = ""
            for t in text:
                whole = self._join(whole, t)
            rows.append([re.match(r"\d+(?:\s*[-\u2013]\s*\d+)?", no.group()).group(), whole])
            used += len(block)
        return (rows, used) if len(rows) > 3 else None

    @staticmethod
    def _drawn_table(lines, i):
        """The rows of a table whose cells are drawn, with the part of it in the next column."""
        rows, end, wide = [], i, None
        heading = [x.row for x in lines[i:i + 1] if x.head]
        while end < len(lines) and lines[end].grid:
            ln = lines[end]
            if wide is not None and ln.grid != lines[end - 1].grid:
                other = ln.grid[2] - ln.grid[1]
                if len(ln.row) != len(rows[0]) or abs(other - wide) > 3 or (ln.page, ln.col) == (lines[end - 1].page, lines[end - 1].col) \
                        or (ln.head and [ln.row] != heading):
                    break
                if ln.head:
                    end += 1
                    continue
            wide = ln.grid[2] - ln.grid[1]
            rows.append(ln.row)
            end += 1
        half = len(rows[0]) // 2
        if heading and len(rows[0]) % 2 == 0 and rows[0][:half] == rows[0][half:]:
            rows = [r[:half] for r in rows] + [r[half:] for r in rows[1:] if any(r[half:])]       # it goes on beside itself
        if heading:                                # "——Slots by Spell Level—— 1st": the name over several columns is not the first one's
            rows[0] = [re.sub(r"^([\u2014\u2013-]{2,})[^\u2014\u2013]+\1\s*(?=\S)", "", c) for c in rows[0]]
        return rows if heading else [[""] * len(rows[0]), *rows], end

    def _paragraph(self, lines, ranks, i, out, names=True):
        """Take one paragraph; a bold name at its head may begin a feature."""
        text, first, at = "", lines[i], i
        if len(first.text) < 45 and any(re.fullmatch(rf"(?:{ANY_CLASS})?\s*(?:{w})", first.text, re.I) for w in CATEGORY.values()):
            out[-1].kinds.append(first.text)       # "Sacred Oath" by itself is what the thing is
            return i + 1
        if first.col % 1 and not BULLET.match(first.text) and not self._name_at_head(first):
            # One of two narrow lists: every line of it is an entry.
            end = i
            while end < len(lines) and lines[end].col == first.col and lines[end].page == first.page and not ranks[end] and len(lines[end].cells) == 1 \
                    and not re.search(r"[.!?:;,]$", lines[end].text) and not BULLET.match(lines[end].text):
                end += 1
            wide = [ln.x1 - ln.x0 for ln in lines[i:end]]
            # Sentences fill their column, and names end where they end.
            if end - i > 3 and sum(1 for w in wide if w < 0.85 * max(wide)) >= 0.3 * len(wide):
                out[-1].parts.extend(("p", "- " + ln.text) for ln in lines[i:end])
                return end
        while at < len(lines):
            ln = lines[at]
            if at > i:
                prev = lines[at - 1]
                if ranks[at] or MARK.match(ln.text) or self._with_condition(lines, at) or self._table(lines, at)[0] or BULLET.match(ln.text):
                    break
                if re.match(r"^\d{1,2}[.)]\s", ln.text) and re.match(r"^\d{1,2}[.)]\s", text):
                    break
                ended = bool(re.search(r"[.!?:)\"]$", prev.text))
                short = self._fits(prev, ln)
                same = ln.col == prev.col and ln.page == prev.page
                if same and ln.gap > (1.22 if ended else 1.35) * self.step:
                    break
                hangs = same and BULLET.match(text) and ln.x0 > first.x0 + 5
                if same and not hangs and ln.x0 > ln.left + 5 and prev.x0 <= prev.left + 2 and (
                        ended or (ln.text[0].isupper() and not BULLET.match(text))):
                    break
                if not same and ended and ln.x0 > ln.left + 5 and not BULLET.match(text):
                    break
                if ITEM_LINE.match(text) or (SPELL_LIST.match(ln.text) and (ended or ITEM_LINE.match(prev.text) or SPELL_LIST.match(text))):
                    break
                if ended and ln.x0 < first.x0 - 5 and BULLET.match(text):
                    break
                if (ended or not same) and self._name_at_head(ln):
                    break
                # "**Mend.** You close one wound" ends with no stop, and short of the edge: the next name in bold begins an entry of its own.
                if short and self._name_at_head(first) and (new := self._name_at_head(ln)) and not re.search(r"\d|\blevel\b", new, re.I):
                    break
                if short and re.match(r"(?:prerequisites?|requirements?)\s*:", text, re.I) and re.match(r"[A-Z]", ln.text):
                    break
                if ended and short and not hangs and not self.indents and re.match(r"^[A-Z\"(]", ln.text):
                    break
            text = self._join(text, ln.text)
            at += 1
        name = self._name_at_head(first) or self._name_at_head(first, stop=False)
        dot = BULLET.match(text)
        if dot and re.match(r"\*+\S", text) and any(k == "table" and re.search(r"\w\*", " ".join(c for r in v for c in r)) for k, v in out[-1].parts[-2:]):
            dot = None                             # the note to a star in the table over it
        if dot:
            text = "- " + text[dot.end():]
        if name:
            rest = text[len(name):].lstrip(" .:")
            title = name.strip(" .:")
            level = level_in_text(rest) or self._title_level(title)[1]
            m = MARK_START.match(rest)
            if names and (m or level):
                new = Section(title, self.body + 0.05, first.page, "run-in")
                new.run_in, new.box = True, first.box
                if m:
                    new.level, new.owner, rest = level_from(m), m.group(3), rest[m.end():]
                new.parts.append(("p", rest))
                out.append(new)
                return at
            text = f"**{title}.** {rest}"
        sec = out[-1]
        if not sec.parts and sec.level is None and sec.title:
            m = MARK_START.match(text)
            if m:
                sec.level, sec.owner, text = level_from(m), m.group(3), text[m.end():]
        sec.parts.append(("p", re.sub(r"\s+", " ", text).strip()))
        sec.last_page = max(sec.last_page, lines[at - 1].page)
        return at

    def _name_at_head(self, ln, stop=True):
        """"Ember Fist. At 3rd level..." with the name in bold -> "Ember Fist."."""
        lead = ""
        for text, bold, italic in ln.runs:
            if bold or (not text.strip() and lead):
                lead += text
            else:
                break
        lead = re.sub(r"\s+", " ", lead).strip()
        after = ln.text[len(lead):].lstrip()
        # With no stop after it, only a short name before a sentence that begins with a capital is one.
        ends = re.search(r"[.:]$", lead) if stop else (
            3 <= len(lead) < 40 and re.match(r"[A-Z][a-z']*\b", after) and lead[-1].isalpha() and sum(w[0].isupper() for w in lead.split()) >= 0.5 * len(lead.split())
            and len(after) > 12 and lead.upper() != lead)
        if 3 <= len(lead) <= 70 and lead != ln.text and ends and re.match(r"[A-Z0-9]", lead) \
                and len(lead.split()) <= 9 and ln.text.startswith(lead):
            return lead
        return None

    def _join(self, a, b):
        if not a:
            return b
        if a.endswith("\u00ad"):
            return a[:-1] + b
        if a.endswith(("-", "\u2010")) and len(a) > 1 and (a[-2].isalnum() or a[-2] == "'") and b[:1].isalnum():
            head = re.search(r"([\w']+)[-\u2010]$", a).group(1)
            tail = re.match(r"[\w'-]+", b).group().rstrip("-")
            before = re.search(r"([\w'-]*?)[\w']+[-\u2010]$", a).group(1)
            whole, linked = (head + tail).lower(), f"{head}-{tail}".lower()
            # Keep the hyphen of "3rd-level" and of a word the page writes so elsewhere.
            linked_by = LINKS.get(head.lower())
            if head[0].isdigit() or tail[0].isupper() or tail[0].isdigit() or tail.lower() == "level" or linked_by and self.words[whole] == 0 and re.fullmatch(linked_by, tail.lower()) \
                    or re.search(r"\d-$", before) and head.lower() in UNITS or before.endswith("-") and head.lower() == "by" or self.words[before.lower() + linked] > self.words[before.lower() + whole] \
                    or (not self.breaks_words and not self.words[before.lower() + whole]):
                return a[:-1] + "-" + b
            return a[:-1] + b
        return f"{a} {b}"

    @staticmethod
    def _title_level(title):
        """("Ember Fist", 3) out of "Level 3: Ember Fist" and its like."""
        m = TITLE_LAST.match(title)
        if m:
            raw = (m.group(2) or m.group(3)).lower()
            n = int(re.match(r"\d+", raw).group()) if raw[0].isdigit() else ORDINALS.index(raw) + 1
            return m.group(1).strip(), n if 1 <= n <= 20 else None
        m = TITLE_FIRST.match(title)
        if m and not re.match(r"(?:spells?|slots?|characters?|hero|adventur)", m.group(3), re.I):
            return m.group(3).strip(), level_from(m)
        return title, None


# --------------------------------------------------------------------------
# sections -> subclasses
# --------------------------------------------------------------------------

SCANNED = "The pages were scanned and their letters read by a program, so look over the words."
# "It has Armor Class 13" is a sentence of a feature; a stat block says no more than the number.
NOT_A_FEATURE = re.compile(r"Casting Time:|(?<!has )(?<!have )(?<!with )(?<!an )(?<!its )(?<!use )(?<!and )(?<!or )(?<!of )(?<!the )Armor Class:?\s*\d|Hit Points:?\s*\d+\s*\(|requires attunement|Hit Dice:", re.I)


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "subclass"


def _flat(name):
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def dice_of(titled):
    """[(title, parts)] -> the tables to roll on, as the app keeps them: every number of the die has its line."""
    out = []
    for title, parts in titled:
        mine = []
        for rows in (rows for kind, rows in parts if kind == "table" and len(rows) > 3 and len(rows[0]) > 1):
            entries = []
            for row in rows[1:]:
                m = re.fullmatch(r"(\d{1,3})(?:\s*[-\u2013]\s*(\d{1,3}))?", row[0].strip())
                if not m or int(m.group(1)) != len(entries) + 1:
                    break
                last = (int(m.group(2)) or 100) if m.group(2) else len(entries) + 1
                filled = [(h, c) for h, c in zip(rows[0][1:], row[1:]) if c]
                text = filled[0][1] if len(filled) == 1 else "; ".join(f"{h}: {c}" if h else c for h, c in filled)
                if not text or not len(entries) < last <= 100:
                    break
                entries += [{"n": n, "text": text, "tone": None} for n in range(len(entries) + 1, last + 1)]
            else:
                if len(entries) in (4, 6, 8, 10, 12, 20, 100):
                    mine.append((next((h for h in rows[0][1:] if h), ""), entries))
        for head, entries in mine:
            out.append({"name": f"{title}: {head}" if len(mine) > 1 and head else title, "die": f"d{len(entries)}", "entries": entries})
    return out


def _level_cell(text):
    m = re.match(rf"^(?:level\s*)?({NTH}|\d{{1,2}})(?:[-\s]*level)?$", text.strip(), re.I)
    if not m:
        return None
    raw = m.group(1).lower()
    n = int(re.match(r"\d+", raw).group()) if raw[0].isdigit() else ORDINALS.index(raw) + 1
    return n if 1 <= n <= 20 else None


def _tables(sec):
    """(levels of features by name, spells by level) out of a section's tables."""
    features, spells = {}, {}
    for kind, rows in sec.parts:
        if kind != "table" or len(rows[0]) < 2:
            continue
        head = [c.lower() for c in rows[0]]
        if re.match(r"1?d\d+\b", head[0]):
            continue                       # a die's numbers are no levels
        # A count ("Spells Known", "Spell Slots") is no spell, and the level's own column neither.
        fit = [i for i, c in enumerate(head) if i and ("feature" in c or "spell" in c) and not re.search(r"known|slot|cantrip|\blevel\b", c)]
        if len([i for i in fit if "spell" in head[i]]) > 1:
            continue                       # one list for each form or land: none of them is everybody's
        if not fit and (len(rows[0]) != 2 or re.search(r"known|slot|cantrip|\d", head[1])):
            continue
        at = fit[0] if fit else 1
        # "Spell Level": spells the hero may choose from, and not ones he is given at a level.
        offered = re.search(r"\bspell[- ]level\b", head[0])
        for row in rows:
            level = _level_cell(row[0])
            if level is None or at >= len(row):
                continue
            # "(fire)" is of the spell's name, and "(only at night, or in the rain)" is a remark.
            cell = re.sub(r"\s*\((?:[^\s()]+\s+){2,}[^()]*(?:\)|$)", "", row[at])
            names = [n.strip() for n in cell.split(",") if n.strip()]
            if "feature" in head[at]:
                features.update({_flat(re.sub(r"\(.*?\)", "", n)): level for n in names})
            elif not offered and ("spell" in head[at] or ("spell" in sec.title.lower() and names)):
                names = [n for n in names if len(re.findall(r"[A-Za-z]", n)) > 2 and len(n) < 50 and not _level_cell(n)]
                if names:
                    spells.setdefault(str(level), []).extend(shown(n) for n in names)
    return features, spells


def _class_of(name, sections, doc, chain, before, levels, said=None):
    """(class, how it is known). Every sign counts, and the plainest count most."""
    if said:
        return said, "said"
    score, plain = Counter(), Counter()
    near = [s.title for s in chain] + [k for s in [*chain, *sections] for k in s.kinds] + before + [sections[0].prose[:400] if sections else ""]
    for c in CLASSES:
        if any(re.search(rf"\b(?:{CATEGORY[c]})\b", t, re.I) for t in near) \
                or any(re.search(rf"\b{c}s?\s+(?:sub-?class|archetype|tradition|conclave|patron|origin)", t, re.I) for t in near):
            plain[c] += 7
        if any(re.fullmatch(rf"(?:the\s+)?{c}s?(?:\s+\w+)?", t.strip(), re.I) for t in [s.title for s in chain] + before):
            plain[c] += 6
        if c in SHAPE and re.search(SHAPE[c], name, re.I):
            plain[c] += 5
        if any(s.owner and re.fullmatch(rf"{c}", s.owner, re.I) for s in sections):
            plain[c] += 6
        for s in sections:
            for kind, rows in s.parts:
                if kind == "table" and any(re.search(rf"\b{c} level", x, re.I) for x in rows[0]):
                    plain[c] += 5
        text = " ".join(f"{s.title} {s.text}" for s in sections)
        score[c] += min(6, 3 * len(re.findall(rf"\b{c} levels?\b|\blevels? in (?:the )?{c}\b", text, re.I)))
        score[c] += min(3, len(re.findall(rf"\b{c}s?\b(?! (?:spell|cantrip))", text, re.I)))
        score[c] += min(6, 3 * len(re.findall(TERMS[c], text, re.I)))
        if re.search(rf"\b{c}s?\b", " ".join([doc.name.replace("_", " ").replace("-", " "), doc.meta, *doc.furniture[:4]]), re.I):
            plain[c] += 4
    for s in chain:                      # "a lamplighter gains the Wick feature. These are available to a lamplighter"
        own = shown(s.title or "")
        if not plain and own.lower() not in CLASSES and 0 < len(own.split()) < 4 and re.search(
                rf"\b(?:an?|every|each) {re.escape(own)}\b[^.]{{0,20}}\b(?:gains?|chooses?|gets?|selects?)\b|\bavailable to (?:an? )?{re.escape(own)}s?\b", s.prose, re.I):
            return own.lower(), "said"
    total = plain + score
    ranked = total.most_common(2)
    if ranked and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]) and ranked[0][1] >= 2:
        best = ranked[0][0]
        return best, "said" if plain[best] else "words"
    hit = PATTERN.get(tuple(sorted(set(levels))))
    return (hit, "levels") if hit else (None, None)


def _edition(sections):
    text = " ".join(f"{s.title} {s.text}" for s in sections)
    new = len(re.findall(r"\blevel \d+\s*:|\blevel \d+ [\w' ]+ feature|\bmagic action\b|\bfocus points?\b|weapon mastery|"
                         r"\bbloodied\b|\bemanation\b|\bheroic inspiration\b|\bstudy action\b", text, re.I))
    old = len(re.findall(r"\b\d+(?:st|nd|rd|th)[- ]level\b|\bki\b", text, re.I))
    return "2024" if new > old else "2014"


def with_levels(doc: Document) -> list[Section]:
    """The sections of a book, each with the level its title, its text or a table gives it."""
    secs = doc.sections
    wide = None                      # "3rd Level" over several titles
    for i, s in enumerate(secs):
        if s.title:
            s.title, level = doc._title_level(s.title)
            s.level = s.level or level
            if s.level is None and wide and (wide.rank == 0 or s.rank < wide.rank or i == secs.index(wide) + 1):
                s.level = wide.level
                s.owner = wide.owner
                if wide.rank == 0 or s.rank >= wide.rank:
                    wide = None
            elif wide and s.rank >= wide.rank:
                wide = None
        elif s.wide:
            wide = s
    # Words under a level that stands over a title belong to nobody yet.
    secs = [s for s in secs if s.title or s.parts]
    for s in secs:
        if s.level is None and s.title and not GENERIC.match(s.title):
            s.level = level_in_text(s.prose)

    levels = {}                      # what the last table of features said
    for s in secs:
        levels = _tables(s)[0] or levels
        s.level = s.level or levels.get(_flat(s.title))
    return secs


# Parts of a class by the game's own words: none of them is a feature, and none is the name of a subclass.
CLASS_PART = re.compile(r"^(?:hit (?:points?|dice|die|point (?:dice|die))(?: at .*)?|(?:class )?proficienc(?:y|ies)|(?:starting )?equipment|quick build|multi-?classing)$", re.I)
NAMELESS = re.compile(r"^Level \d+ feature$")
CLASS_FIRST = re.compile(rf"^(?:{ANY_CLASS})s?\s*:\s*\S", re.I)
# "Marsh Oath Spells" is the title of a table, however large: the subclass is "Marsh Oath".
SPELLS_OF = re.compile(r"\s+(?:(?:origin|expanded|specialization|specialist|patron|conclave) )?spells?(?: list)?$", re.I)
# Features for a class that everybody has, in place of its own or beside them.
FOR_ALL = re.compile(rf"^(?:(?:new|optional|variant|alternat(?:e|ive)|additional|revised|expanded)\s+)+(?:(?:{ANY_CLASS})s?(?:'s?)?\s+)?class(?:\s+(?:feature|option)s?(?: variants?)?)?$", re.I)


def is_feature(s):
    t = s.title.strip(" :") if s.title else ""
    # "3rd-level Marsh Oath feature" is said over the words, and the name of the feature is not seen: a feature of Marsh Oath all the same.
    if not t and s.level and s.owner and s.titled_owner and s.parts:
        return not NOT_A_FEATURE.search(s.text[:500])
    # "Druid:" over the next subclass is the class's name, and "Druid: Circle of Reeds" is the next subclass: no features of the one before.
    return bool(s.level and t and not JUNK.match(t) and t.lower() not in CLASSES and not CLASS_FIRST.match(t) and not CLASS_PART.match(t)
                and not NOT_A_FEATURE.search(s.text[:500]) and not re.search(r"\bfeatures$", t, re.I)
                and not (re.match(r"cantrips?\b", t, re.I) and not re.search(r"\byou\b", s.prose, re.I)))


def _names_over(secs):
    """A title with features of three levels under it is the name they stand under, though its own text says "at 3rd level"."""
    for i, s in enumerate(secs):
        if s.level and s.title and not s.run_in and not s.box and s.printed == s.title and not re.match(rf"\W*(?:\w+ ){{0,6}}?(?:{NTH}[- ]level|level \d+)\b", s.prose, re.I) \
                and not re.search(r"\bfollowing options\b", s.prose, re.I):
            under = set()
            for x in secs[i + 1:]:
                if x.title and not x.run_in and x.rank >= s.rank - 0.1:
                    break
                if x.level and x.title and not x.run_in and not x.box and level_in_text(x.prose[:120]) == x.level:
                    under.add(x.level)
            if len(under) > 2 and min(under) >= s.level:
                s.level = None


def find_subclasses(doc: Document, document: str, secs: list[Section] | None = None) -> tuple[list[dict], list[dict]]:
    """(subclass records, whole classes as {title, text, page})."""
    secs = with_levels(doc) if secs is None else secs
    # A title that is a line of a spell (its name, "Range: 60 feet") heads no feature and no subclass: the spell has it.
    spell = getattr(doc, "spell_lines", None) or set()
    secs = [s for s in secs if not (s.title and (s.page, _flat(s.printed)) in spell)]
    _names_over(secs)
    titles = {_flat(s.title) for s in secs if s.title}
    for s in secs:
        s.titled_owner = bool(s.owner) and s.owner.lower() not in CLASSES and (len(s.owner.split()) > 1 or _flat(s.owner) in titles)
    # "Druid: Circle of Reeds", set like a feature, names the next subclass all the same.
    last = None
    for s in secs:
        if s.title and not s.run_in and CLASS_FIRST.match(s.title):
            s.rank = max(s.rank, last or 0)
            last = s.rank
    marked = [s for s in secs if is_feature(s)]
    if not marked:
        return [], []

    # What a title stands under: the nearest larger one, and what is over that.
    def chain_of(i):
        out, rank = [], secs[i].rank
        for j in range(i - 1, -1, -1):
            s = secs[j]
            if s.title and s.rank > rank + 0.1 and not s.run_in and not (s.box and NOT_A_FEATURE.search(s.text[:500])):
                out.append(s)            # the box of a companion is among the features, and over none
                rank = s.rank
        return out

    def anchor_like(s):
        name, cls = class_named(s.title)
        return bool(cls or any(re.search(p, name, re.I) for p in SHAPE.values()) and 2 <= len(name.split()) <= 7)

    groups = []                      # {head, chain, items: [sections]}
    now = None
    for i, s in enumerate(secs):
        feature = is_feature(s)
        if now is not None:
            top = now["rank"]
            if s.title and NOT_A_FEATURE.search(s.text[:500]):
                # A creature under a smaller title, with more features after it, is of the feature that calls it.
                after = next((x for x in secs[i + 1:] if is_feature(x) or x.title and x.rank > top + 0.1), None)
                if re.match(r"hit points?$", s.title, re.I) or not (now["chain"] and (s.box or s.rank < top - 0.1) and after is not None and is_feature(after) and abs(after.rank - top) <= 0.1):
                    now = None       # a spell or a creature between them
                else:
                    now["pets"].append(s)
            elif not feature and s.title and not s.run_in and s.rank > top + 0.1:
                now = None           # a larger title: something new begins
            elif not feature and s.title and abs(s.rank - top) <= 0.1 and not now["chain"]:
                # All titles alike, so a new subclass shows by its name or by the levels.
                nxt = next((x for x in secs[i + 1:] if x.level), None)
                last = [x.level for x in now["items"] if x.level]
                if anchor_like(s) or (nxt and last and nxt.level < last[-1] and nxt.level <= 3):
                    now = None
        if feature:
            chain = chain_of(i)
            if now is None or [id(c) for c in chain[:1]] != now["key"] and s.rank >= now["rank"] - 0.1:
                start = i
                lead = []
                if not chain:        # its own title is one like the features'
                    floor = groups[-1]["end"] if groups else -1
                    j = i - 1
                    while j > floor and not is_feature(secs[j]) and secs[j].title:
                        lead.insert(0, secs[j])
                        j -= 1
                    # A name that stands nearer than an introduction's.
                    named = [k for k, x in enumerate(lead) if anchor_like(x)]
                    lead = lead[named[-1]:] if named else lead
                    skip = [k for k, x in enumerate(lead) if not GENERIC.match(x.title) and not JUNK.match(x.title)]
                    lead = lead[skip[0]:] if skip else lead
                    head = lead[0] if lead else None
                    items = lead[1:]
                else:
                    items = []
                    j = i - 1        # titles like a feature's, before the first level is named
                    while j >= 0 and secs[j] is not chain[0]:
                        x = secs[j]
                        if x.title and abs(x.rank - s.rank) <= 0.1 and not is_feature(x):
                            items.insert(0, x)
                        elif x.title and items:
                            items[0].parts.append(("p", f"**{x.title}.**"))
                            items[0].parts.extend(x.parts)
                        j -= 1
                    head = None
                now = {"head": head, "chain": chain, "key": [id(c) for c in chain[:1]], "rank": s.rank,
                       "items": items, "start": start, "end": i, "pets": []}
                groups.append(now)
        if now is not None and (feature or s.title or s.parts):
            now["items"].append(s)
            now["end"] = i

    found, classes = [], []
    doc.many_subclasses = len({_flat(c.title) for g in groups for c in ([g["head"]] if g["head"] else []) + g["chain"][:1] if c.title and anchor_like(c)}) > 3
    for g in groups:
        records, whole = _group(g, secs, doc, document, is_feature)
        found.extend(records)
        classes.extend(whole)
    # Two halves of one: a page between them held a picture or a table of its own.
    # So are "Marsh Oath" and "Marsh Oath Magic" of one class, side by side: a line under one feature says a word more than the others.
    out, less = {}, re.compile(r"\s+(?:domain|magic|spells?|features?)$", re.I)
    for r in found:
        near = next((x for x in found if x is not r and x["class"] == r["class"] and _flat(x["name"]) == _flat(less.sub("", r["name"]))
                     and x["pages"][0] - 1 <= r["pages"][0] <= x["pages"][1] + 1), None) if r["class"] and less.search(r["name"]) else None
        if near:
            r["name"], r["id"] = near["name"], near["id"]
        key = _flat(r["name"])
        if key in out and out[key]["class"] == r["class"]:
            own = lambda f: (_flat(f["name"]), _flat(f["text"][:60]))          # noqa: E731 - two of one name with other words are two
            had = {own(f) for f in out[key]["features"]}
            out[key]["features"] = sorted(out[key]["features"] + [f for f in r["features"] if own(f) not in had],
                                          key=lambda f: f["level"])
            out[key]["pages"] = [min(out[key]["pages"][0], r["pages"][0]), max(out[key]["pages"][1], r["pages"][1])]
        else:
            out[key if key not in out else f"{key}{len(out)}"] = r
    return list(out.values()), classes


def _group(g, secs, doc, document, is_feature):
    items = g["items"]
    top = max(s.rank for s in items if is_feature(s))
    # Which titles are features: those that name a level, and those that look the same.
    built, tables, spells = [], {}, {}
    for s in items:
        f, sp = _tables(s)
        tables.update(f)
        for k, v in sp.items():
            spells.setdefault(k, []).extend(x for x in v if x not in spells.get(k, []))
    for s in [*([g["head"]] if g["head"] else []), *g["chain"][:1]]:
        f, sp = _tables(s)
        tables = {**f, **tables}
        spells = {**sp, **spells}
    for s in items:
        if JUNK.match(s.title):
            built.append(None)
            continue
        if re.search(r"\bfeatures?$", s.title, re.I) and any(k == "table" for k, _ in s.parts) and len(s.prose) < 300:
            continue                 # the table of levels has said what it had to say
        alike = s.title and not s.run_in and (abs(s.rank - top) <= 0.1 or bool(built and built[-1] and built[-1]["sec"].owner and s.style == built[-1]["sec"].style))
        known = _flat(s.title) in tables if s.title else False
        if is_feature(s) and (s.rank >= top - 0.1 or s.run_in or s.owner or True) or (alike and s.parts) or known:
            built.append({"sec": s, "parts": list(s.parts), "level": s.level or tables.get(_flat(s.title)),
                          "guess": not (s.level or tables.get(_flat(s.title)))})
        elif built and built[-1]:
            if s.title:
                name = s.printed or s.title
                inline = s.parts and s.parts[0][0] == "p" and not s.parts[0][1].startswith("- ")
                built[-1]["parts"].append(("p", f"**{name}.** {s.parts[0][1]}" if inline else f"**{name}.**"))
                built[-1]["parts"].extend(s.parts[1:] if inline else s.parts)
            else:
                built[-1]["parts"].extend(s.parts)
            built[-1]["sec"].last_page = max(built[-1]["sec"].last_page, s.last_page)
    built = [b for b in built if b]
    # Behind the last feature stands the heading of the list that is chosen from ("Marsh Tricks", "... can use these tricks"), or that says nothing to "you": it is none itself.
    while len(built) > 1 and built[-1]["guess"] and not built[-1]["sec"].run_in and (m := re.search(r"\b(\w{4,}s)$", built[-1]["sec"].title.strip(" :"))) \
            and (re.search(rf"\bthese {re.escape(m.group(1))}\b", built[-1]["sec"].prose, re.I) or not re.search(r"\byou\b|\|", built[-1]["sec"].text, re.I)) and not re.search(r"\b\d+(?:st|nd|rd|th)[ -]level\b", built[-1]["sec"].prose):
        built.pop()

    # One heading, two subclasses in it: the lines "3rd-level X feature" tell them apart.
    split, last = {}, None
    for b in built:
        owner = b["sec"].owner
        if owner and (owner.lower() in CLASSES or owner.lower() in ("optional", "subclass", "class", "bonus", "additional")):
            owner = None
        last = _flat(owner) if owner else last
        split.setdefault(last, []).append(b)
        if owner:
            b["owner"] = owner
    if None in split and len(split) > 1:
        first = next(k for k in split if k)
        split[first] = split.pop(None) + split[first]
    order = {id(b): i for i, b in enumerate(built)}
    out, whole = [], []
    for key, mine in split.items():
        mine.sort(key=lambda b: order[id(b)])
        owner = next((b["owner"] for b in mine if b.get("owner")), None)
        chain = ([g["head"]] if g["head"] else []) + g["chain"]
        titles = [c for c in chain if not GENERIC.match(re.sub(r"\s+features$", "", c.title, flags=re.I)) and not CLASS_PART.match(c.title.strip(" :"))]
        source, said, head = "inferred", None, None
        if owner:
            source = "text"
            pool = titles + [s for s in reversed(secs[:g["end"]]) if s.title and not is_feature(s)]
            near = mine[0]["sec"].page
            head = next((c for c in pool if _flat(owner) == _flat(c.title) and near - 3 <= c.page <= near), None) \
                or next((c for c in pool if len(_flat(c.title)) > 3 and near - 3 <= c.page <= near and re.match(rf"(?:the )?{re.escape(c.title.strip(' :'))} (?:origin|domain|patron|conclave|archetype|tradition|speciali[sz]ation|sub-?class)$", owner, re.I)), None) \
                or next((c for c in pool if _flat(owner) in _flat(c.title) and len(c.title) < 60), None)
            name, said = class_named(re.sub(r"\s+features?$", "", head.title, flags=re.I)) if head else (owner, None)
            if head and re.fullmatch(rf"(?:{ANY_CLASS})\s+(.+)", name, re.I) and _flat(name).endswith(_flat(owner)):
                name = owner                       # "Paladin Oath of the Marsh", which its features call "Oath of the Marsh"
        elif titles:
            source, head = "anchor", titles[0]
            name, said = class_named(re.sub(r"\s+features$", "", head.title, flags=re.I))
        elif (head := _said_beside(g, secs, mine)) is not None:
            source = "anchor"
            name, said = class_named(re.sub(r"\s+features$", "", head.title, flags=re.I))
        elif any(FOR_ALL.match(c.title.strip(" :")) for c in chain):
            name, said = "Optional Class", None
        elif (cls := next((c.title.strip(" :").lower() for c in chain if c.title.strip(" :").lower() in CLASSES), None)) and re.search(
                rf"\b{cls} subclass\b|\bas an? {cls}, you gain the following", " ".join(s.text for s in items + chain), re.I):
            continue                 # the features of the class itself, under its own name
        else:
            name, said = class_named(re.sub(r"[_-]+", " ", doc.meta or doc.name))
            name = re.sub(r"\s*(?:\(\d+\)|v\d[\d.]*|final|copy)\s*$", "", name, flags=re.I) or doc.name
            if doc.many_subclasses:
                name, said = "Optional Class", None        # a book of many subclasses is none itself: these are of the class
        name = re.sub(r"\s*[(\[]?\bv(?:er(?:sion)?)?\.? ?\d[\d.]*[)\]]?$", "", shown(name), flags=re.I) or shown(name)       # "Reed Walker (v1.2)"
        if (source == "anchor" and SPELLS_OF.search(name) and re.fullmatch("|".join(["origin", "oath", "domain", "patron", "circle", "pact", *(w for w in CLASSES)]), SPELLS_OF.sub("", name), re.I)):
            continue                 # "Origin Spells" is a word of the game and no name
        name = SPELLS_OF.sub("", name) if SPELLS_OF.search(name) and _over_spells(name, head, secs, owner) else name
        if head is not None and _flat(head.title) != _flat(name):          # named by the title of its list of spells: its story stands under the title that is the name
            told = next((s for s in reversed(secs[:g["end"]]) if s.title and _flat(s.title) == _flat(name) and s.rank > head.rank and len(s.prose) > 60 and mine[0]["sec"].page - 3 <= s.page <= mine[0]["sec"].page), None)
            head = told or head
        for_all = bool(FOR_ALL.match(name))
        if not for_all and re.fullmatch(r"(?:(?:new|additional|expanded|optional|class|other)\b\s*)*", name, re.I):
            continue                 # a list of spells
        none = False                 # features by level that are of no subclass: they are told, and kept with what is not recognised
        text = " ".join(b["sec"].prose for b in mine)
        if head and re.search(rf"\b(?:the|all|any|every|each) (?:{ANY_CLASS})\b[^.]{{0,20}}\bsubclass(?:es)?\b", head.prose, re.I) and re.search(r"\bfrom your (?:chosen )?subclass\b", text, re.I):
            none = True              # a rule for whoever has a subclass, and none itself
        intro = head if head else (g["chain"][0] if g["chain"] else None)
        around = [s for s in ([intro] if intro else []) + [c for c in chain if c is not intro]]
        everything = " ".join(s.text for s in around) + " " + " ".join(s.text for s in items if s not in g["pets"])
        if re.search(r"\bHit (?:Dice|Die|Point Die)\b", everything) and re.search(r"\bProficienc|\bSaving Throws?\b", everything) \
                and not owner:
            whole.append({"title": name, "text": "\n\n".join(f"{b['sec'].title}\n{b['sec'].text}" for b in mine),
                          "page": mine[0]["sec"].page, "secs": [_with(b) for b in mine]})
            continue
        if name.lower() in CLASSES and not owner:
            continue                 # features for the class itself
        levels = [b["level"] for b in mine if b["level"]]
        if not owner and not for_all and len(mine) > 20 and sum(b < a for a, b in zip(levels, levels[1:])) > 5:
            none = True              # levels that begin again and again are of many things, each with its own: no subclass is so
        other = [m.group(1).lower() for b in mine if (m := re.fullmatch(r"(\w+) level \d+", b["sec"].title.strip(" :"), re.I))]
        if other and not owner and len(other) >= 0.5 * len(levels) and not any(w in CLASSES or w in ("class", "character", "hero", "subclass") for w in other):
            none = True              # "Curse Level 2": the levels are of the curse, and not of a class
        if not owner and not for_all and len(mine) > 8 and len(levels) < 0.25 * len(mine):
            none = True              # a subclass gives each thing at a level: one level among many titles is that of something else
        strong = for_all or owner or said or any(re.search(p, name, re.I) for p in SHAPE.values()) \
            or any(GENERIC.match(c.title) and c.title for c in chain)
        if len(mine) < 2 and not strong or not levels:
            continue
        if not strong and (len(set(levels)) < 2 or not re.search(r"\byou\b", text, re.I)):
            continue
        # What stands just over the name, and just under it, often says the class.
        where = next((i for i, s in enumerate(secs) if s is head), None) if head else None
        before = [s.title for s in secs[max(0, where - 2):where] if s.title] if where else []
        before += [s.prose[-120:] for s in secs[max(0, where - 1):where]] if where else []
        if where is not None:
            for s in secs[where + 1:where + 3]:
                if s.title and GENERIC.match(s.title):
                    before.append(s.title)
        cls, how = _class_of(name, [*([intro] if intro else []), *[_with(b) for b in mine]], doc, chain, before, levels, said)
        feats = features_of([{**b, "title": shown(b["sec"].title) or (f"Level {b['level']} feature" if b["sec"].owner and b["level"] else name)} for b in mine], levels[0] if levels else 3)
        feats.sort(key=lambda f: f["level"])
        pages = [min(s.page for s in [b["sec"] for b in mine] + ([head] if head else [])),
                 max(b["sec"].last_page for b in mine)]
        lede = [p for k, p in intro.parts if k == "p"] if intro and (source != "inferred" or intro is head) else []
        for s in secs[where + 1:where + 3] if where is not None else []:
            if s.title and GENERIC.match(s.title) and s not in items:
                lede += [p for k, p in s.parts if k == "p"]
        out.append(record_of(doc, document, name, cls, how, feats, lede, pages, spells if len(split) == 1 else None, source,
                             _edition([_with(b) for b in mine]), next((k for c in ([head] if head else []) + around for k in c.kinds), ""), dice_of([(shown(b["sec"].title) or name, b["parts"]) for b in mine])))
        if for_all:
            out[-1]["ofClass"] = True
        if none:
            out[-1]["ofNone"] = True
    return out, whole


def _said_beside(g, secs, mine):
    """The title that names these features where only general words stand over them ("Martial Archetype"), or None.

    It is the one that the title of their table says ("Reed Archer Features"), the line above or under the general
    one, or the one with the story right before the first feature."""
    first = next(i for i, s in enumerate(secs) if s is mine[0]["sec"] or s is g["items"][0])
    fit = lambda s: s.title and not GENERIC.match(s.title.strip(" :")) and not JUNK.match(s.title) and not FOR_ALL.match(s.title.strip(" :")) and not CLASS_PART.match(s.title.strip(" :"))   # noqa: E731
    ours = {_flat(b["sec"].title) for b in mine}
    for s in [*reversed(secs[max(0, first - 4):first]), *g["items"][:3]]:
        bare = re.sub(r"\s+features?$", "", s.title or "", flags=re.I)
        # The table says the name of the title over it with a word more: that title is the name, and its story stands under it.
        large = next((x for x in secs[max(0, first - 6):first] if x.title and x is not s and _flat(x.title) == _flat(bare) and x.rank >= s.rank), None) if bare != s.title else None
        if large is not None:
            return large
        if bare != s.title and not GENERIC.match(bare) and bare.lower() not in CLASSES and (len(ours & set(_tables(s)[0])) > 1 or not s.prose):
            return s
    over = g["chain"][0] if g["chain"] else None
    if over is None or not any(re.fullmatch(rf"(?:the\s+)?(?:{w})", over.title.strip(" :"), re.I) for w in CATEGORY.values()):
        return None
    at = next(i for i, s in enumerate(secs) if s is over)
    if at and fit(secs[at - 1]) and abs(secs[at - 1].rank - over.rank) <= 0.1 and not secs[at - 1].parts:
        return secs[at - 1]
    after = secs[at + 1] if at + 1 < len(secs) else None
    return after if after is not None and fit(after) and not is_feature(after) and len(after.prose) > 60 and at + 1 < first + 1 else None


def _over_spells(name, head, secs, owner):
    """Is "Marsh Oath Spells" the title of the Marsh Oath's list, and not "School of Lost Spells" by its own name?"""
    bare = SPELLS_OF.sub("", name)
    if re.search(r"\bof(?: the)?$", bare, re.I):
        return False
    if not any(re.search(p, bare, re.I) for p in SHAPE.values()) or len(bare.split()) < 3:
        return True
    return head is None or any(k == "table" for k, _ in head.parts) or bool(_tables(head)[1]) or owner is not None and _flat(owner) == _flat(bare) \
        or any(x.title and x is not head and _flat(x.title) == _flat(bare) for x in secs) or bool(re.search(rf"\b{re.escape(bare)}\b(?! spells?\b)", " ".join(x.prose for x in secs[:400]), re.I))


def features_of(built, start=3):
    """[{title, sec, parts, level, guess}] -> the features as the app stores them."""
    feats, ids = [], Counter()
    for b in built:
        level = b["level"]
        if not level:
            sp = _tables(b["sec"])[1]
            level = min(map(int, sp)) if sp else start
        start = level
        fid = _slug(b["title"])
        ids[fid] += 1
        feats.append({"id": fid if ids[fid] == 1 else f"{fid}-{ids[fid]}", "name": b["title"], "level": level,
                      "text": "\n\n".join(p if k == "p" else markdown(p) for k, p in b["parts"]).strip(),
                      "terms": [], "costs": [], "effects": [], "mappingStatus": "unmapped",
                      **({"levelGuessed": True} if b["guess"] else {})})
    return feats


def _off_paper(doc, pages):
    cut = [p["number"] for p in doc.pages if p.get("off") and pages[0] <= p["number"] <= pages[1]]
    return f"On page {cut[0]} some words run off the edge of the paper, so they are not in the PDF. " if cut else ""


def record_of(doc, document, name, cls, how, feats, lede, pages, spells, source, edition, subtitle="", rolls=(), notes=()):
    return {
        "id": _slug(name), "name": name, "class": cls, "classSource": how, "kind": "subclass",
        "ruleset": edition, "features": feats,
        "flavor": {"eyebrow": document, "subtitle": subtitle, "quote": "", "lede": lede},
        "rollTables": list(rolls), "spellTable": {"byLevel": spells} if spells else None,
        "designNotes": list(notes), "pages": pages, "adapter": "pdf", "fidelity": "low", "nameSource": source,
        "extractionWarning": f"Read from pages {pages[0]} to {pages[1]} of a PDF, which has no marks for titles and levels. "
                             + (SCANNED + " " if doc.ocr else "") + _off_paper(doc, pages)
                             + ("Nothing on the page names this subclass, so check its name. " if source == "inferred" else "")
                             + "Compare the features with the page before you save.",
        **({"ocr": True} if doc.ocr else {}),
        "source": {"document": document, "licenseUrl": None, **({"version": doc.version} if doc.version else {})}}


def _with(b):
    """A feature's section with what was joined to it."""
    s = Section(b["sec"].title, b["sec"].rank, b["sec"].page)
    s.kinds = b["sec"].kinds
    s.parts, s.owner, s.level = b["parts"], b["sec"].owner, b["level"]
    return s
