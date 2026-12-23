"""Every look, worked out from the stylesheets, and measured.

There are fourteen looks (the house style, the DM's desk, twelve classes) and
two lights. Nobody will look at all twenty-eight after changing one hex, so
this reads design.css and class-themes.css the way a browser does - which
rules match, which wins, what each variable comes to - and computes the
contrast of every pair of colours the rules put together. Text needs 4.5 to 1,
the edge of a control or a mark needs 3 to 1 (WCAG 2.2 AA).

It is a small cascade, not a CSS engine: it knows the kinds of selector the
token blocks use and refuses any other in a rule that sets a token, so a clever
selector cannot slip past unmeasured.
"""
from __future__ import annotations

import re
import unittest

from tests._harness import ROOT

UI = ROOT / "app" / "ui"
FONTS = ROOT / "app" / "data" / "fonts"
CLASSES = ("barbarian", "bard", "cleric", "druid", "fighter", "monk", "paladin",
           "ranger", "rogue", "sorcerer", "warlock", "wizard")
LIGHTS = ("light", "dark")
PAGE, CARD, FIELD = "--bg", "--panel", "--paper"
SURFACES = (PAGE, CARD, FIELD)
CHARTS = tuple(f"--chart-{i}" for i in range(1, 7))

# (what is read, what it stands on)
TEXT = (
    [(ink, on) for ink in ("--ink", "--muted", "--accent-text", "--accent-2")
     for on in (*SURFACES, "--pattern-line")]
    + [(ink, on) for ink in ("--ok", "--warn", "--bad", "--bad-text") for on in SURFACES]
    + [("--gold", CARD), ("--gold", FIELD)]
    + [("--on-accent", "--accent"), ("--on-accent-2", "--accent-2-fill")]
    + [("--zinc", f"--{s}-fill") for s in ("ok", "warn", "bad")]
    + [(ink, on) for ink in ("--chrome-ink", "--chrome-dim", "--chrome-gold")
       for on in ("--chrome", "--chrome-raised")]
    + [("--chrome-ink", "--chrome-well"), ("--nav-ink", "--nav-current")]
    + [("--panel", "--ink")]                      # the toast
)
MARKS = (
    [("--accent", on) for on in SURFACES] + [("--line", CARD), ("--line", FIELD)]
    + [("--focus", on) for on in SURFACES] + [("--gold", PAGE)]
    + [("--crest", CARD), ("--crest-2", CARD)]
    + [("--chrome-gold", "--chrome-well"), ("--chrome-dim", "--chrome-well")]
    + [(c, on) for c in (*CHARTS, "--chart-good", "--chart-warn", "--chart-bad")
       for on in (CARD, FIELD)]
)


# --------------------------------------------------------------------------
# a small cascade
# --------------------------------------------------------------------------

def rules(css: str, dark_only: bool = False) -> list[tuple[str, dict, bool]]:
    """[(selector, declarations, is it inside the dark media query)]"""
    out = []
    i = 0
    while True:
        m = re.compile(r"\s*([^{}]+?)\s*\{").match(css, i)
        if not m:
            return out
        depth, j, quoted = 1, m.end(), False
        while depth:
            ch = css[j]
            if ch == '"':
                quoted = not quoted
            elif not quoted:
                depth += (ch == "{") - (ch == "}")
            j += 1
        head, body = m.group(1), css[m.end():j - 1]
        if head.startswith("@media"):
            if "prefers-color-scheme: dark" in head:
                out += rules(body, True)
        elif not head.startswith("@"):
            decls = {}
            for d in re.split(r";(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)", body):
                name, _, value = d.partition(":")
                if value:
                    decls[name.strip()] = value.strip()
            out += [(s.strip(), decls, dark_only) for s in head.split(",")]
        i = j


PART = re.compile(r":root|\[[\w-]+(?:='[^']*')?\]|:not\(\[[\w-]+(?:='[^']*')?\]\)")


def matches(compound: str, attrs: dict, is_root: bool) -> bool | None:
    """Does one step of a selector match? None if it is not a kind we know."""
    if PART.sub("", compound):
        return None
    for part in PART.findall(compound):
        if part == ":root":
            if not is_root:
                return False
            continue
        name, _, value = part.replace(":not(", "").strip("[]()").partition("=")
        has = name in attrs and (not value or attrs[name] == value.strip("'"))
        if has == part.startswith(":not"):
            return False
    return True


class Sheet:
    def __init__(self, *css: str):
        self.rules = []
        for text in css:
            self.rules += rules(re.sub(r"/\*.*?\*/", "", text, flags=re.S))

    def tokens(self, root: dict, child: dict | None = None, system_dark: bool = False) -> dict:
        """Every variable on <html>, or on an element with these attributes in it."""
        computed: dict = {}
        for is_root, attrs in ((True, root), (False, child)):
            if attrs is None:
                continue
            won: dict = {}
            for order, (sel, decls, dark_only) in enumerate(self.rules):
                if dark_only and not system_dark:
                    continue
                steps = sel.split()
                last = matches(steps[-1], attrs, is_root)
                if last is None or len(steps) > 2:
                    if any(k.startswith("--l-") or k.startswith("--d-") for k in decls):
                        raise AssertionError(f"a palette under a selector this cannot read: {sel}")
                    continue
                if not last or (len(steps) == 2 and (is_root or not matches(steps[0], root, True))):
                    continue
                weight = (len(PART.findall(sel)), order)
                for name, value in decls.items():
                    if name.startswith("--") and weight >= won.get(name, ((-1, -1),))[0]:
                        won[name] = (weight, value)
            own = {k: v for k, (_w, v) in won.items()}
            # A variable is worked out where it is set, then handed down as is.
            done: dict = {}

            def value_of(name, seen=()):
                if name in done:
                    return done[name]
                if name not in own:
                    return computed.get(name, "")
                if name in seen:
                    raise AssertionError(f"{name} is defined by itself")
                done[name] = re.sub(r"var\((--[\w-]+)(?:,[^()]*)?\)",
                                    lambda m: value_of(m.group(1), (*seen, name)), own[name])
                return done[name]

            computed = {**computed, **{k: value_of(k) for k in own}}
        return computed


# --------------------------------------------------------------------------
# contrast
# --------------------------------------------------------------------------

def luminance(colour: str) -> float:
    if not re.fullmatch(r"#[0-9a-f]{6}", colour):
        raise ValueError(f"not a plain colour: {colour!r}")
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def over(wash: str, ground: str) -> str:
    """An rgba() laid on a solid colour."""
    r, g, b, a = [float(x) for x in re.fullmatch(r"rgba\((.+)\)", wash).group(1).split(",")]
    under = [int(ground[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c * a + u * (1 - a)):02x}" for c, u in zip((r, g, b), under))


def looks():
    yield "house", {"data-seat": "player"}
    yield "desk", {"data-seat": "dm"}
    for c in CLASSES:
        yield c, {"data-seat": "player", "data-class": c}


def problems(sheet: Sheet) -> list[str]:
    """Every pair, in every look, in both lights, that a person could not read."""
    bad = []
    every = {(name, light): sheet.tokens({**attrs, "data-theme": light})
             for name, attrs in looks() for light in LIGHTS}

    def need(where, t, front, back, least):
        try:
            got = contrast(t[front], t[back])
        except (KeyError, ValueError) as exc:
            bad.append(f"{where}: {front} on {back}: {exc}")
            return
        if got < least:
            bad.append(f"{where}: {front} on {back} is {got:.2f}, needs {least}")

    for (name, light), t in every.items():
        where = f"{name}, {light}"
        for front, back in TEXT:
            need(where, t, front, back, 4.5)
        for front, back in MARKS:
            need(where, t, front, back, 3)
        t = {**t, "chip": over(t["--etch"], t["--panel"])}
        need(where, t, "--ink", "chip", 4.5)
        # The lines behind loose text are only ever the colour checked above,
        # or one that is checked here.
        for ink in set(re.findall(r"%23([0-9a-f]{6})", t["--page-pattern"])):
            need(where, {**t, "pattern": f"#{ink}"}, "--muted", "pattern", 4.5)
        # A hero's name keeps its colour in somebody else's list.
        for other in CLASSES:
            guest = {**t, "guest": every[(other, light)]["--accent-text"]}
            need(f"{other}'s name in {where}", guest, "guest", "--panel", 4.5)
    return bad


# --------------------------------------------------------------------------

class Design(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = (UI / "design.css").read_text(encoding="utf-8")
        cls.themes = (UI / "class-themes.css").read_text(encoding="utf-8")
        cls.sheet = Sheet(cls.base, cls.themes)

    def test_every_look_can_be_read(self):
        self.assertEqual(problems(self.sheet), [])

    def test_a_broken_colour_is_caught(self):
        """The control: one wrong token in one class must turn this file red."""
        good = self.sheet.tokens({"data-class": "bard", "data-theme": "light"})["--muted"]
        a = self.themes.index("[data-class='bard']")
        broken = self.themes[:a] + self.themes[a:].replace(
            f"--l-muted: {good}", "--l-muted: #c9a9b5", 1)
        self.assertNotEqual(broken, self.themes)
        found = problems(Sheet(self.base, broken))
        self.assertTrue(found)
        self.assertTrue(all(p.startswith("bard, light: --muted") for p in found), found)

    def test_a_missing_colour_is_caught(self):
        broken = re.sub(r"  --chart-3: #\w+;\n", "", self.base)
        self.assertTrue(any("--chart-3" in p for p in problems(Sheet(broken, self.themes))))

    def test_the_system_and_the_switch_give_the_same_dark(self):
        for name, attrs in looks():
            asked = self.sheet.tokens({**attrs, "data-theme": "dark"})
            followed = self.sheet.tokens(attrs, system_dark=True)
            self.assertEqual(followed, asked, name)
            card = {"data-class": "druid"}
            self.assertEqual(self.sheet.tokens(attrs, card, system_dark=True),
                             self.sheet.tokens({**attrs, "data-theme": "dark"}, card), name)

    def test_daylight_chosen_beats_a_dark_system(self):
        for name, attrs in looks():
            self.assertEqual(self.sheet.tokens({**attrs, "data-theme": "light"}, system_dark=True),
                             self.sheet.tokens(attrs), name)

    def test_a_class_never_reaches_the_desk(self):
        for light in LIGHTS:
            plain = self.sheet.tokens({"data-seat": "dm", "data-theme": light})
            for c in CLASSES:
                worn = self.sheet.tokens({"data-seat": "dm", "data-class": c, "data-theme": light})
                self.assertEqual(worn, plain, f"{c}, {light}")

    def test_one_heros_card_wears_its_own_class_anywhere(self):
        colours = [k for k, v in self.sheet.tokens({}).items() if re.fullmatch(r"#\w{6}", v)
                   and not re.match(r"--[ld]-", k)]
        for light in LIGHTS:
            for c in CLASSES:
                alone = self.sheet.tokens({"data-class": c, "data-theme": light})
                for seat, host in (("player", "wizard"), ("dm", None)):
                    root = {"data-seat": seat, "data-theme": light}
                    if host:
                        root["data-class"] = host
                    card = self.sheet.tokens(root, {"data-class": c})
                    self.assertEqual({k: card[k] for k in colours}, {k: alone[k] for k in colours},
                                     f"{c} in {host or 'the desk'}, {light}")
                    if seat == "dm":
                        self.assertEqual(card["--frame"], "none")
                        self.assertIn("Alegreya Sans", card["--heading-face"])

    def test_twelve_that_differ_in_more_than_colour(self):
        t = {c: self.sheet.tokens({"data-class": c, "data-theme": "light"}) for c in CLASSES}
        shape = lambda svg: re.sub(r"%23[0-9a-f]{3,6}", "", svg)                  # noqa: E731
        for name in ("--page-pattern", "--frame", "--chrome-edge", "--panel", "--accent"):
            self.assertEqual(len({shape(x[name]) if "svg" in x[name] else x[name]
                                  for x in t.values()}), 12, name)
        self.assertGreaterEqual(len({x["--heading-face"] for x in t.values()}), 8)

    def test_no_small_type_and_no_spaced_capitals(self):
        css = re.sub(r"/\*.*?\*/", "", self.base + self.themes, flags=re.S)
        sizes = [float(n) for n in re.findall(r"font-size:[^;{}]*?([\d.]+)px", css)]
        # The selectors that lift old inline sizes name the sizes they lift.
        css_only = re.sub(r"\[style\*='[^']*'\]", "", css)
        sizes = [float(n) for n in re.findall(r"font-size:[^;{}]*?([\d.]+)px", css_only)]
        self.assertGreater(len(sizes), 50)
        self.assertGreaterEqual(min(sizes), 13)
        self.assertNotIn("text-transform", css)
        for em in re.findall(r"letter-spacing:\s*([\d.]+)em", css):
            self.assertLessEqual(float(em), .02)

    def test_heading_faces_never_set_a_number(self):
        for css, faces in ((self.themes, None), (self.base, "Cinzel")):
            for body in re.findall(r"@font-face \{(.*?)\}", css, re.S):
                if faces and faces not in body:
                    continue
                spans = re.search(r"unicode-range: ([^;]+)", body).group(1)
                for span in spans.split(", "):
                    lo, _, hi = span[2:].partition("-")
                    self.assertFalse(int(lo, 16) <= ord("5") <= int(hi or lo, 16), body)

    def test_every_face_is_here_offline_and_credited(self):
        named = set(re.findall(r"fonts/([\w-]+\.woff2)", self.base + self.themes))
        held = {p.name for p in FONTS.glob("*.woff2")}
        self.assertEqual(named, held)
        worker = (ROOT / "app" / "sw.js").read_text(encoding="utf-8")
        for f in sorted(held):
            self.assertIn(f"'./data/fonts/{f}'", worker)
        credits = (ROOT / "ATTRIBUTION.md").read_text(encoding="utf-8")
        for family in re.findall(r"font-family: '([^']+)'; font-style", self.base + self.themes):
            self.assertIn({"Plex Mono": "IBM Plex Mono"}.get(family, family), credits)


if __name__ == "__main__":
    unittest.main()
