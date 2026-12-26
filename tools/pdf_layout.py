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

import re
from collections import Counter
from statistics import median

LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
             "\ufb05": "st", "\ufb06": "st", "\u00a0": " ", "\u2007": " ", "\u202f": " ", "\u2019": "'",
             "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u200b": "", "\ufeff": ""}
LIG = str.maketrans(LIGATURES)
BULLET = re.compile(r"^[\u2022\u25cf\u25aa\u25e6\u2023\u00b7\u25a0\u25c6\uf0b7\uf0a7\u2217*]\s*|^[-\u2013]\s+")
BOLD = re.compile(r"bold|black|heavy|demi|[-,]bd\b", re.I)
ITALIC = re.compile(r"ital|obli", re.I)
SMALLCAPS = re.compile(r"small ?caps|caps\b|SC\b")


class Line:
    """One printed line, or one row of a table when it has more than one cell."""

    __slots__ = ("cells", "runs", "text", "size", "bold", "italic", "caps", "x0", "x1", "y", "page", "col",
                 "left", "right", "gap", "margin", "box")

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
        # Where each cell begins, for a table's columns.
        self.cells = [(c["text"], c["x0"], c["x1"]) for c in cells]


# --------------------------------------------------------------------------
# one page: letters -> lines in reading order
# --------------------------------------------------------------------------


# A symbol font uses the private codes too, and there U+F06C is a dot and no "l".
SYMBOLS = re.compile(r"symbol|dingbat|w[ei][bn]g?dings|awesome|icon|glyph|marlett", re.I)
VOWEL = re.compile(r"[aeiouy]", re.I)


def _own_code(t):
    return len(t) == 1 and "\uf020" <= t <= "\uf0ff" and not "\uf07f" <= t <= "\uf0a0"


def plain_letters(chars: list[dict]) -> None:
    """Put right, in place, the letters of a page before anybody reads them.

    Some title fonts keep "A" under the private code U+F041. Such a font is told
    from one of symbols by its name, and by what it spells: letters that touch,
    with vowels among them. And a title with a shadow is printed twice, a hair
    apart: the second is dropped, and the one that stays knows it (`twice`)."""
    coded = {}
    for c in chars:
        if _own_code(c.get("text") or ""):
            coded.setdefault(c.get("fontname") or "", []).append(c)
    for font, mine in coded.items():
        if SYMBOLS.search(font):
            continue
        words, last = [""], None
        for c in mine:
            ch = chr(ord(c["text"]) - 0xF000)
            if last is not None and ch.isalpha() and abs(c["bottom"] - last["bottom"]) < 1 and abs(c["x0"] - last["x1"]) < 0.2 * c["size"]:
                words[-1] += ch
            else:
                words.append(ch if ch.isalpha() else "")
            last = c if ch.isalpha() else None
        spelled = sum(len(w) for w in words if len(w) > 2 and VOWEL.search(w) and len(set(w.lower())) > 2)
        if spelled > 0.5 * sum(map(len, words)):
            for c in mine:
                c["text"] = chr(ord(c["text"]) - 0xF000)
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


def _letters(page):
    x0, top, x1, bottom = page.bbox
    out = []
    for c in page.chars:
        t = c.get("text") or ""
        if not t.strip("\x00") or not c.get("upright", True) or c["size"] < 3:
            continue
        if c["x1"] < x0 or c["x0"] > x1 or c["bottom"] < top or c["top"] > bottom:
            continue
        m = c.get("matrix")
        t = "\u2022" if t == "(cid:127)" else t.translate(LIG)      # the dot as reportlab writes it
        if t:
            out.append({"t": t, "x0": c["x0"], "x1": c["x1"], "top": c["top"], "size": c["size"],
                        "y": -m[5] if m else c["bottom"], "font": c.get("fontname") or "", "twice": c.get("twice", False)})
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
        beside = [o for o in chars if o is not cap and o["t"].strip() and o["size"] < 1.3 * body
                  and cap["y"] - 0.75 * cap["size"] < o["y"] <= cap["y"] + 2
                  and -3 < o["x0"] - cap["x1"] < 0.6 * cap["size"]]
        if beside:
            first = min(beside, key=lambda o: (round(o["y"]), o["x0"]))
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
    if width < 250 or len(spans) < 5:
        return []
    best = None
    for i in range(45):
        x = left + width * (0.28 + i * 0.01)
        blocked = lefts = rights = both = 0
        ly, ry = [], []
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
            both += bool(a and b)
        # Prose on both sides, side by side: a table's narrow first column is not that.
        if lefts < 3 or rights < 2 or max(ly) < min(ry) or max(ry) < min(ly) or blocked > lefts + rights:
            continue
        # The widest clear band wins, and its middle is the cut.
        if best is None or blocked < best[0]:
            best = [blocked, [x]]
        elif blocked == best[0] and x - best[1][-1] < 0.015 * width:
            best[1].append(x)
    if not best:
        return []
    x = median(best[1])
    more = []
    if width > 700:                       # three columns, or two pages side by side
        more = _gutters(spans, left, x) + _gutters(spans, x, right)
    return sorted([x, *more])


def _cell(chars, body):
    """Letters -> one cell: its words, and how they look."""
    chars = sorted(chars, key=lambda c: c["x0"])
    solid = [c for c in chars if c["t"].strip()]
    apart = [b["x0"] - a["x1"] for a, b in zip(solid, solid[1:]) if b["x0"] > a["x0"]]
    # Titles are sometimes set with air between all their letters.
    air = max(0.0, median(apart)) if len(apart) > 3 else 0.0
    runs, prev, twice = [], None, 0
    for c in chars:
        style = (bool(BOLD.search(c["font"])), bool(ITALIC.search(c["font"])))
        twice += c["twice"]
        if prev is not None:
            if c["t"] == prev["t"] and c["t"].strip() and c["x0"] - prev["x0"] < 0.15 * c["size"]:
                twice += 1                # printed twice, a hair apart: that is how some make bold
                continue
            space = c["x0"] - prev["x1"] > air + 0.2 * min(c["size"], prev["size"])
            if space and prev["t"].strip() and c["t"].strip():
                runs[-1][0] += " "
        if runs and (tuple(runs[-1][1:]) == style or not c["t"].strip()):
            runs[-1][0] += c["t"]
        else:
            runs.append([c["t"], *style])
        prev = c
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


def _which(image):
    """The number a picture has in its file: the same picture has the same."""
    return getattr(image.get("stream"), "objid", None) or id(image)


def read_page(page, number: int) -> dict:
    """{lines, width, height, picture}. `picture` is a page with nothing to read."""
    chars = _letters(page)
    solid = [c for c in chars if c["t"].strip()]
    odd = sum(1 for c in solid if c["t"].startswith("(cid:") or "\ue000" <= c["t"][0] <= "\uefff" or c["t"] == "\ufffd")
    height = float(page.bbox[3] - page.bbox[1])
    if len(solid) < 15 or odd > 0.3 * len(solid):
        drawn = bool(page.images) or len(page.curves) > 100 or odd > 0
        return {"lines": [], "height": height, "picture": drawn, "number": number}
    size = height * float(page.bbox[2] - page.bbox[0])
    # The picture of a scan is cut to the page. Paper drawn for a web page hangs
    # over its edges, and is the same picture on page after page.
    x0, y0, x1, y1 = page.bbox
    under = next((_which(i) for i in page.images if (min(i["x1"], x1) - max(i["x0"], x0)) * (min(i["bottom"], y1) - max(i["top"], y0)) > 0.8 * size
                  and i["x1"] - i["x0"] < 1.3 * (x1 - x0)), None)
    body = Counter(round(c["size"] * 2) / 2 for c in solid).most_common(1)[0][0]
    _drop_caps(chars, body)
    rows = [sorted(r, key=lambda c: c["x0"]) for r in _rows(chars)]
    spans = [(r[0]["y"], _gaps(r)) for r in rows]
    left, right = min(c["x0"] for c in solid), max(c["x1"] for c in solid)
    cuts = _gutters(spans, left, right)
    lines, waiting = [], [[] for _ in range(len(cuts) + 1)]

    def flush():
        for col in waiting:
            lines.extend(col)
            col.clear()

    # A box over all columns is read whole, before what stands under it.
    bands, inside = _wide_boxes(page, cuts), None
    wide = [any(a < x < b for x in cuts for a, b in covered) for _, covered in spans]
    for order in (range(1, len(spans)), range(len(spans) - 2, -1, -1)):
        for i in order:                       # a row of a wide table, though no cell of it stands on the cut
            j = i - 1 if order.step > 0 else i + 1
            wide[i] = wide[i] or bool(cuts and wide[j] and min(len(spans[i][1]), len(spans[j][1])) > 4 and abs(spans[i][0] - spans[j][0]) < 3 * body)
    for (at, covered), row, over in zip(spans, rows, wide):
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
    flush()
    lines = _rows_of_tables(lines)
    for a, b in zip(lines, lines[1:]):
        b.gap = b.y - a.y if b.col == a.col and b.y > a.y else 0.0
    y0 = -(float(page.bbox[3]))
    for ln in lines:
        at = (ln.y - y0) / height if ln.y < 0 else ln.y / height
        ln.margin = "top" if at < 0.09 else "foot" if at > 0.915 else None
    _boxes(page, lines, body)
    # Words that run off the paper: a browser prints a column too many that way, cut through.
    off = sum(1 for c in solid if c["x1"] > x1 + 1) > 2
    return {"lines": lines, "height": height, "picture": False, "number": number, "under": under, "off": off,
            "drawn": bool(page.images) or len(page.curves) > 5}


def _wide_boxes(page, cuts):
    """(top, foot) of every tinted box or frame that stands over a cut between columns."""
    out = []
    height = float(page.bbox[3] - page.bbox[1])
    for d in [*page.rects, *page.curves] if cuts else []:
        top, foot = -d["y1"], -d["y0"]
        if 40 < foot - top < 0.8 * height and any(d["x0"] < x - 60 and d["x1"] > x + 60 for x in cuts) \
                and (d.get("stroke") or (d.get("fill") and 0.5 < _shade(d.get("non_stroking_color"))[0] < 0.985)):
            out.append((top, foot))
    return out


def _rows_of_tables(lines):
    """A table whose cells are set to the middle of their row, and two lists side by side.

    A name of one line stands there between the two lines of its text, nearer
    than one line of a paragraph can follow another."""
    out, i = [], 0
    while i < len(lines):
        j, near = i, 0
        while j + 1 < len(lines) and lines[j + 1].col == lines[i].col and 0 < lines[j + 1].y - lines[j].y <= 1.32 * min(lines[j].size, lines[j + 1].size):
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
    found, rules = [], []
    for d in sorted(drawn, key=lambda d: (round(d["x0"]), -d["y1"])):
        x0, x1, top, foot = d["x0"], d["x1"], -d["y1"], -d["y0"]
        light, tint = _shade(d.get("non_stroking_color") if d.get("fill") else d.get("stroking_color"))
        if foot - top < 2.5:
            if light < 0.4 and tint < 0.1:
                rules.append((x0, x1, top, foot))
        elif foot - top > 0.8 * height:
            continue                       # the paper itself
        elif d.get("fill") and 0.5 < light < 0.985:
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
    for n, (x0, x1, top, foot, how) in enumerate(found):
        inside = [ln for ln in lines if x0 - 3 <= ln.x0 and ln.x1 <= x1 + 3 and top - 1 < ln.y - 0.3 * ln.size < foot + 1]
        if len(inside) > 1 or (inside and how == "rules"):
            for ln in inside:
                ln.box = ln.box or (page.page_number, n, how)


# --------------------------------------------------------------------------
# levels, in all the ways people write them
# --------------------------------------------------------------------------

ORDINALS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
            "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()
NTH = rf"(?:\d{{1,2}}\s?(?:st|nd|rd|th)|{'|'.join(ORDINALS)})"
AT = rf"(?:({NTH})[-\s]+level|(?:level|lvl\.?)\s+(\d{{1,2}}))"
MARK = re.compile(rf"^\(?{AT}(?:\s+(.{{2,45}}?))??\s+(?:sub ?class\s+|class\s+)?(?:feature|ability|trait|talent)s?\)?[.:]?$", re.I)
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
    rf"^(?:the\s+)?(?:new\s+)?(?:(?:{ANY_CLASS})s?(?:'s?)?\s*)?(?:{'|'.join(CATEGORY.values())}|sub-?class(?:es)?(?:\s+(?:options?|features?))?"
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
SPELL_LIST = re.compile(r"^(?:cantrips?|\d(?:st|nd|rd|th)[- ]level|at will|\d+/(?:day|rest))\b[^.]{0,40}:", re.I)
SMALL = {"of", "the", "and", "a", "an", "or", "in", "to", "for", "with", "on", "at", "by"}


def shown(raw: str) -> str:
    """A title as a name: capitals only where a name has them, no rank before it."""
    t = re.sub(r"\s+", " ", raw).strip(" :.,-\u2013\u2014*")
    if t != t.upper() or not any(c.isalpha() for c in t):
        return t
    return " ".join(w if any(c.isdigit() for c in w) else w.lower() if i and w.lower() in SMALL
                    else "-".join(p.capitalize() for p in w.split("-")) for i, w in enumerate(t.split()))


# --------------------------------------------------------------------------
# the whole document
# --------------------------------------------------------------------------


class Section:
    """A title and what stands under it. The first one of a file has no title."""

    def __init__(self, title="", rank=0.0, page=1, style=None):
        self.title, self.rank, self.page, self.style = title, rank, page, style
        self.last_page = page
        self.ends = page           # of its last line; last_page is also the page of the next title
        self.parts = []            # ("p", text) or ("table", rows)
        self.level = self.owner = None
        self.wide = False          # its level holds for the titles under it too
        self.run_in = False
        self.box = None            # the box its title stands in
        self.kinds = []            # lines that say what it is: "Ranger Archetype"

    @property
    def text(self):
        return "\n\n".join(p if kind == "p" else markdown(p) for kind, p in self.parts)

    @property
    def prose(self):
        return " ".join(p for kind, p in self.parts if kind == "p")


def markdown(rows):
    width = max(len(r) for r in rows)
    lines = ["| " + " | ".join([c.replace("|", "/") for c in r] + [""] * (width - len(r))) + " |" for r in rows]
    return "\n".join([lines[0], "|" + "---|" * width, *lines[1:]])


# The buyer's name or number, stamped on every page by the shop. It is nobody's
# to keep: it goes before anything else sees it.
BUYER = re.compile(r"\border\s*(?:#|no\b\.?|number|id)\s*:?\s*\w*\d{3,}|\b(?:licen[sc]ed|sold) to\b.{3,}|"
                   r"\b(?:purchased|downloaded|prepared|printed)\b[^.]{0,20}\b(?:by|for)\b.*(?:@|\d{4,})|\S+@\S+\.\w+.*\d{4,}", re.I)
READ_BY = re.compile(r"paper ?capture|clearscan|\bocr|tesseract|abbyy|finereader|omnipage|scansoft|readiris|hiddentext", re.I)


# A browser prints letters, and none of its pages is a scan.
FROM_WEB = re.compile(r"skia/pdf|chrom(?:e|ium)/|headlesschrome|firefox/|wkhtmltopdf|weasyprint|prince \d", re.I)


def _mend(lines):
    """Put right what a reading program is known to get wrong, and nothing it may have right."""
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


CONTENTS = re.compile(r"^(.*?[^\s.].*?)\s*(?:\.\s?){4,}\s*(\d+)?$")


class Document:
    def __init__(self, pages: list[dict], name: str = "", title: str = "", made_by: str = ""):
        self.name, self.meta = name, title
        # A scan whose letters a program has read has a picture under its words.
        # Paper that a web page or a publisher lays under all pages is one picture.
        paper = Counter(p["under"] for p in pages if p.get("under"))
        shared = sum(n for n in paper.values() if n > 1)
        self.ocr = bool(READ_BY.search(made_by)) or (
            sum(paper.values()) > 0.6 * len(pages) and any(p["lines"] for p in pages)
            and shared < 0.5 * sum(paper.values()) and not FROM_WEB.search(made_by))
        if self.ocr:
            for p in pages:
                _mend(p["lines"])
        self.count = len(pages)
        self.scanned = sum(1 for p in pages if p["picture"])
        sizes = Counter()
        for p in pages:
            for ln in p["lines"]:
                sizes[ln.size] += len(ln.text)
        self.body = sizes.most_common(1)[0][0] if sizes else 10.0
        # A table's or a box's own type, if a little larger than the book's, is text still.
        # No title begins small, ends with a comma or a full stop, or has cells.
        words, count = Counter(), Counter()
        for p in pages:
            for ln in p["lines"]:
                if not ln.bold and not ln.caps:
                    count[ln.size] += 1
                    words[ln.size] += len(ln.cells) > 1 or ln.text[0].islower() or ln.text[-1] in ".,;"
        self.plain = {k for k, n in count.items() if n >= 20 and self.body < k < 1.35 * self.body and words[k] > 0.3 * n}
        self.furniture, self.buyer, self.contents = [], set(), []
        self.outline = next((p["outline"] for p in pages if p.get("outline")), [])
        self.use_contents = True         # pdf_chapters: one sign of several
        self.pages = pages
        lines = self._without_furniture(pages)
        self.lines = lines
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
        self.words = Counter(w.lower() for ln in lines for w in re.findall(r"[A-Za-z][A-Za-z'-]+", ln.text))
        said = re.search(r"\bv(?:ersion )?\s?(\d+(?:\.\d+)+)\b", " ".join([title, name, *self.furniture]), re.I)
        self.version = said.group(1) if said else None
        self.sections = self._sections(lines)

    # -- headers, footers, page numbers, contents ---------------------------

    def _without_furniture(self, pages):
        def key(ln):
            return (re.sub(r"\d+", "#", ln.text.lower()), round(ln.size))
        seen = Counter()
        for p in pages:
            seen.update({key(ln) for ln in p["lines"] if ln.margin})
        def heads(p, i):
            """A title that many pages happen to begin with ("Bonus Proficiencies") stands right over its text."""
            ln, below = p["lines"][i], p["lines"][i + 1:i + 2]
            return ln.margin == "top" and ln.size > 1.25 * self.body and seen[key(ln)] < 0.2 * len(pages) and bool(below) \
                and below[0].col == ln.col and 0 < below[0].y - ln.y < 1.6 * ln.size
        out = []
        for p in pages:
            for i, ln in enumerate(p["lines"]):
                t = ln.text
                if (ln.margin or ln.size < 0.85 * self.body) and BUYER.search(t) and len(t) < 160:
                    self.buyer.add(t)
                    continue
                if ln.margin and (seen[key(ln)] >= (2 if len(pages) <= 6 else 3) and not heads(p, i)
                                  or re.fullmatch(r"[\W_]*(?:page\s*)?(?:\d{1,4}|[ivxl]{1,5})(?:\s*(?:/|of)\s*\d+)?[\W_]*", t, re.I)
                                  or (ln.size <= self.body and re.search(r"^\d+\s*\||\|\s*\d+$", t))
                                  or (ln.size < 0.95 * self.body and re.search(r"^\d+\s|\s\d+$", t))
                                  or (ln.margin == "foot" and ln.size < 0.88 * self.body and ln.gap != 0
                                      and ln.gap > 1.3 * ln.size)):
                    self.furniture.append(t)
                    continue
                listed = CONTENTS.match(t)
                if listed:                                         # a line of the contents
                    no = listed.group(2) or next((x.text for x in p["lines"] if re.fullmatch(r"\d{1,4}", x.text) and x.x0 > ln.x0
                                                  and abs(x.y - ln.y) < 0.6 * ln.size and x.x0 - ln.x1 < 60), None)
                    self.contents.append({"title": listed.group(1).strip(" ."), "page": int(no) if no else None,
                                          "x0": ln.x0, "col": ln.col, "size": ln.size, "bold": ln.bold})
                    continue
                if ln.margin and re.search(r"homebrewery|gm ?binder|^https?://|©|\ball rights reserved", t, re.I):
                    continue
                out.append(ln)
        edges = {}
        for ln in out:
            lo, hi = edges.get((ln.page, ln.col), (ln.x0, ln.x1))
            edges[ln.page, ln.col] = min(lo, ln.x0), max(hi, ln.x1)
        for ln in out:
            ln.left, ln.right = edges[ln.page, ln.col]
        return out

    # -- titles -------------------------------------------------------------

    def _rank(self, ln) -> float:
        """How much a line stands out. 0 is a line of plain text."""
        t = ln.text
        if len(ln.cells) > 1 or len(t) > 80 or len(t.split()) > 11 or len(t) < 3 or BULLET.match(t):
            return 0.0
        if not re.match(r"^[\"'(]?[A-Z0-9\u00c0-\u00de]", t) or not any(c.isalpha() for c in t):
            return 0.0
        if t.endswith((".", ",", ";")) and not re.search(r"\bfeature\.$", t) and not (t[-1] == "," and ln.size > 1.3 * self.body):
            return 0.0
        larger = ln.size - self.body
        if ln.size in self.plain:
            larger = 0.0
        if larger < 0.9 and not (ln.bold or ln.caps) or ln.size < 0.85 * self.body:
            return 0.0
        return ln.size + (0.4 if ln.bold else 0) + (0.2 if ln.caps else 0)

    def _sections(self, lines):
        ranks = [self._rank(ln) for ln in lines]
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
            if mark and not self._in_table(lines, i):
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
                       and lines[i + 1].col == ln.col and 0 < lines[i + 1].gap <= 1.45 * ln.size
                       and len(title) + len(lines[i + 1].text) < 90 and self._runs_on(lines[i], lines[i + 1])):
                    i += 1
                    title += " " + lines[i].text
                new = Section(title, rank, ln.page, self._style(ln))
                new.box = ln.box
                out.append(new)
                i += 1
                continue
            rows, after = self._table(lines, i)
            if rows:
                sec.parts.append(("table", rows))
                sec.last_page = max(sec.last_page, lines[after - 1].page)
                i = after
                continue
            i = self._paragraph(lines, ranks, i, out)
        return [s for s in out if s.title or s.parts or s.level]

    def _style(self, ln):
        return (round(ln.size * 2) / 2, ln.bold, ln.caps)

    def _runs_on(self, a, b):
        """A title too long for its column goes on in the next line."""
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
        return len(lines[i].cells) > 1 or (i and len(lines[i - 1].cells) > 1 and lines[i].x0 > lines[i - 1].x0 + 3)

    def _table(self, lines, i):
        """Rows from line i on, and the line after them; none when it is no table."""
        page, col = lines[i].page, lines[i].col
        end = i
        rows = []
        starts = []
        while end < len(lines) and lines[end].page == page and lines[end].col == col:
            ln = lines[end]
            cells = ln.cells
            if len(cells) == 1:
                m = re.match(r"^(\d{1,2}(?:st|nd|rd|th)?(?:\s*[-\u2013]\s*\d+)?)\s+([A-Z].*)$", ln.text)
                if m and re.search(r"\d(?:st|nd|rd|th)$", m.group(1)) and not re.match(r"level\b", m.group(2), re.I):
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

    def _paragraph(self, lines, ranks, i, out, names=True):
        """Take one paragraph; a bold name at its head may begin a feature."""
        text, first, at = "", lines[i], i
        if len(first.text) < 45 and any(re.fullmatch(rf"(?:{ANY_CLASS})?\s*(?:{w})", first.text, re.I) for w in CATEGORY.values()):
            out[-1].kinds.append(first.text)       # "Sacred Oath" by itself is what the thing is
            return i + 1
        while at < len(lines):
            ln = lines[at]
            if at > i:
                prev = lines[at - 1]
                if ranks[at] or MARK.match(ln.text) or self._table(lines, at)[0] or BULLET.match(ln.text):
                    break
                if re.match(r"^\d{1,2}[.)]\s", ln.text) and re.match(r"^\d{1,2}[.)]\s", text):
                    break
                ended = bool(re.search(r"[.!?:)\"]$", prev.text))
                short = self._fits(prev, ln)
                same = ln.col == prev.col and ln.page == prev.page
                if same and ln.gap > (1.22 if ended else 1.35) * self.step:
                    break
                if same and ln.x0 > ln.left + 5 and prev.x0 <= prev.left + 2 and (
                        ended or (ln.text[0].isupper() and not BULLET.match(text))):
                    break
                if not same and ended and ln.x0 > ln.left + 5 and not BULLET.match(text):
                    break
                if ITEM_LINE.match(text) or SPELL_LIST.match(ln.text):
                    break
                if ended and ln.x0 < first.x0 - 5 and BULLET.match(text):
                    break
                if ended and self._name_at_head(ln):
                    break
                hangs = same and BULLET.match(text) and ln.x0 > first.x0 + 5
                if ended and short and not hangs and not self.indents and re.match(r"^[A-Z\"(]", ln.text):
                    break
            text = self._join(text, ln.text)
            at += 1
        name = self._name_at_head(first)
        dot = BULLET.match(text)
        if dot:
            text = "- " + text[dot.end():]
        if name:
            rest = text[len(name):].lstrip(" .:")
            title = name.strip(" .:")
            level = level_in_text(rest) or self._title_level(title)[1]
            m = MARK_START.match(rest)
            if names and (m or level):
                new = Section(title, self.body + 0.05, first.page, "run-in")
                new.run_in = True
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

    def _name_at_head(self, ln):
        """"Ember Fist. At 3rd level..." with the name in bold -> "Ember Fist."."""
        lead = ""
        for text, bold, italic in ln.runs:
            if bold or (not text.strip() and lead):
                lead += text
            else:
                break
        lead = re.sub(r"\s+", " ", lead).strip()
        if 3 <= len(lead) <= 70 and lead != ln.text and re.search(r"[.:]$", lead) and re.match(r"[A-Z0-9]", lead) \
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
                    or re.search(r"\d-$", before) and head.lower() in UNITS or before.endswith("-") and head.lower() == "by" or self.words[before.lower() + linked] > self.words[before.lower() + whole]:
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
NOT_A_FEATURE = re.compile(r"Casting Time:|Armor Class:?\s*\d|Hit Points:?\s*\d+\s*\(|requires attunement|Hit Dice:", re.I)


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "subclass"


def _flat(name):
    return re.sub(r"[^a-z0-9]+", "", name.lower())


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
        at = next((i for i, c in enumerate(head) if "feature" in c or "spell" in c), 1)
        for row in rows:
            level = _level_cell(row[0])
            if level is None or at >= len(row):
                continue
            names = [n.strip() for n in row[at].split(",") if n.strip()]
            if "feature" in head[at]:
                features.update({_flat(re.sub(r"\(.*?\)", "", n)): level for n in names})
            elif "spell" in head[at] or ("spell" in sec.title.lower() and names):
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


def is_feature(s):
    return bool(s.level and s.title and not JUNK.match(s.title) and not NOT_A_FEATURE.search(s.text[:500])
                and not re.search(r"\bfeatures$", s.title, re.I))


def find_subclasses(doc: Document, document: str, secs: list[Section] | None = None) -> tuple[list[dict], list[dict]]:
    """(subclass records, whole classes as {title, text, page})."""
    secs = with_levels(doc) if secs is None else secs
    marked = [s for s in secs if is_feature(s)]
    if not marked:
        return [], []

    # What a title stands under: the nearest larger one, and what is over that.
    def chain_of(i):
        out, rank = [], secs[i].rank
        for j in range(i - 1, -1, -1):
            s = secs[j]
            if s.title and s.rank > rank + 0.1 and not s.run_in:
                out.append(s)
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
                now = None           # a spell or a creature between them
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
                       "items": items, "start": start, "end": i}
                groups.append(now)
        if now is not None and (feature or s.title or s.parts):
            now["items"].append(s)
            now["end"] = i

    found, classes = [], []
    for g in groups:
        records, whole = _group(g, secs, doc, document, is_feature)
        found.extend(records)
        classes.extend(whole)
    # Two halves of one: a page between them held a picture or a table of its own.
    out = {}
    for r in found:
        key = _flat(r["name"])
        if key in out and out[key]["class"] == r["class"]:
            had = {_flat(f["name"]) for f in out[key]["features"]}
            out[key]["features"] = sorted(out[key]["features"] + [f for f in r["features"] if _flat(f["name"]) not in had],
                                          key=lambda f: f["level"])
            out[key]["pages"][1] = max(out[key]["pages"][1], r["pages"][1])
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
        alike = s.title and abs(s.rank - top) <= 0.1 and not s.run_in
        known = _flat(s.title) in tables if s.title else False
        if is_feature(s) and (s.rank >= top - 0.1 or s.run_in or s.owner or True) or (alike and s.parts) or known:
            built.append({"sec": s, "parts": list(s.parts), "level": s.level or tables.get(_flat(s.title)),
                          "guess": not (s.level or tables.get(_flat(s.title)))})
        elif built and built[-1]:
            if s.title:
                built[-1]["parts"].append(("p", f"**{s.title}.**" if not s.parts or s.parts[0][0] != "p"
                                           else f"**{s.title}.** {s.parts[0][1]}"))
                built[-1]["parts"].extend(s.parts if not s.parts or s.parts[0][0] != "p" else s.parts[1:])
            else:
                built[-1]["parts"].extend(s.parts)
            built[-1]["sec"].last_page = max(built[-1]["sec"].last_page, s.last_page)
    built = [b for b in built if b]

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
        titles = [c for c in chain if not GENERIC.match(re.sub(r"\s+features$", "", c.title, flags=re.I))]
        source, said, head = "inferred", None, None
        if owner:
            source = "text"
            pool = titles + [s for s in reversed(secs[:g["end"]]) if s.title and not is_feature(s)]
            head = next((c for c in pool if _flat(owner) in _flat(c.title) and len(c.title) < 60), None)
            name, said = class_named(re.sub(r"\s+features$", "", head.title, flags=re.I)) if head else (owner, None)
        elif titles:
            source, head = "anchor", titles[0]
            name, said = class_named(re.sub(r"\s+features$", "", head.title, flags=re.I))
        else:
            name, said = class_named(re.sub(r"[_-]+", " ", doc.meta or doc.name))
            name = re.sub(r"\s*(?:\(\d+\)|v\d[\d.]*|final|copy)\s*$", "", name, flags=re.I) or doc.name
        name = shown(name)
        text = " ".join(b["sec"].prose for b in mine)
        intro = head if head else (g["chain"][0] if g["chain"] else None)
        around = [s for s in ([intro] if intro else []) + [c for c in chain if c is not intro]]
        everything = " ".join(s.text for s in around) + " " + " ".join(s.text for s in items)
        if re.search(r"\bHit (?:Dice|Die|Point Die)\b", everything) and re.search(r"\bProficienc|\bSaving Throws?\b", everything) \
                and not owner:
            whole.append({"title": name, "text": "\n\n".join(f"{b['sec'].title}\n{b['sec'].text}" for b in mine),
                          "page": mine[0]["sec"].page})
            continue
        if name.lower() in CLASSES and not owner:
            continue                 # features for the class itself
        levels = [b["level"] for b in mine if b["level"]]
        strong = owner or said or any(re.search(p, name, re.I) for p in SHAPE.values()) \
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
        feats = features_of([{**b, "title": shown(b["sec"].title) or name} for b in mine], levels[0] if levels else 3)
        feats.sort(key=lambda f: f["level"])
        pages = [min(s.page for s in [b["sec"] for b in mine] + ([head] if head else [])),
                 max(b["sec"].last_page for b in mine)]
        lede = [p for k, p in intro.parts if k == "p"] if intro and (source != "inferred" or intro is head) else []
        for s in secs[where + 1:where + 3] if where is not None else []:
            if s.title and GENERIC.match(s.title) and s not in items:
                lede += [p for k, p in s.parts if k == "p"]
        out.append(record_of(doc, document, name, cls, how, feats, lede, pages, spells if len(split) == 1 else None, source,
                             _edition([_with(b) for b in mine]), next((k for c in ([head] if head else []) + around for k in c.kinds), "")))
    return out, whole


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


def record_of(doc, document, name, cls, how, feats, lede, pages, spells, source, edition, subtitle=""):
    return {
        "id": _slug(name), "name": name, "class": cls, "classSource": how, "kind": "subclass",
        "ruleset": edition, "features": feats,
        "flavor": {"eyebrow": document, "subtitle": subtitle, "quote": "", "lede": lede},
        "rollTables": [], "spellTable": {"byLevel": spells} if spells else None,
        "designNotes": [], "pages": pages, "adapter": "pdf", "fidelity": "low", "nameSource": source,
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
