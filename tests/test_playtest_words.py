"""docs/PLAYTEST.md, the script for an evening at the table: its words are the screen's.

What this does not measure: whether the evening fits in an evening, whether the
steps come in a good order, and whether the questions are the right ones.

Run: python3 -m unittest tests.test_playtest_words
"""
from __future__ import annotations

import json
import re
import unittest

from tests._harness import ROOT

SCRIPT = (ROOT / "docs/PLAYTEST.md").read_text(encoding="utf-8")
STEPS, REST = SCRIPT.split("# Note sheet", 1)
ROWS = re.findall(r"^\| ([^|`]+) \| `(app/[^`]+)` \| `(\w+)` \|$", REST, re.M)
TOP = re.compile(r"^(?:export )?(?:default )?(?:async )?(?:function\*? (\w+)|(?:const|let) (\w+) = )", re.M)


def flat(text):
    return " ".join(text.split())


def body(src, name):
    """From where the function begins to where the next one at the edge of the file does."""
    heads = [(m.start(), m[1] or m[2]) for m in TOP.finditer(src)] + [(len(src), None)]
    return "".join(src[a:b] for (a, n), (b, _) in zip(heads, heads[1:]) if n == name)


class TheScript(unittest.TestCase):
    def test_every_word_stands_where_the_script_says(self):
        self.assertGreater(len(ROWS), 40)
        bold = {flat(w) for w in re.findall(r"\*\*(.+?)\*\*", STEPS, re.S)} - {"bold", "A save.", "A reaction.", "A hit.", "Healing."}
        self.assertEqual(bold - {w for w, _, _ in ROWS}, set(), "bold in a step, and in no row of the table")
        self.assertEqual({w for w, _, _ in ROWS} - bold, set(), "a row for a word no step has")
        for word, file, fn in ROWS:
            with self.subTest(word=word, file=file):
                src = body((ROOT / file).read_text(encoding="utf-8"), fn).replace("\\u2026", "\u2026")
                self.assertTrue(src, f"no {fn} in {file}")
                self.assertRegex(src, r"(?:['\"`]|\})" + re.escape(word) + r"(?:['\"`]| \$\{)", f"{fn} says it no more")

    def test_it_is_for_this_version(self):
        first = SCRIPT.splitlines()[0]
        version = ".".join((ROOT / "VERSION").read_text(encoding="utf-8").strip().split(".")[:2])
        self.assertRegex(first, rf"^For Toon Anvil {re.escape(version)}\b")
        self.assertIn("with the checks", first)

    def test_three_srd_lines_are_the_apps(self):
        book = json.loads((ROOT / "app/data/compendium/glossary.json").read_text(encoding="utf-8"))
        entries = {e["id"]: flat(e["text"]) for e in (book if isinstance(book, list) else book["entries"])}
        steps = flat(STEPS)
        for entry, quote in (
                ("influence", "The GM chooses the check, which has a default DC equal to 15 or the monster's Intelligence score, whichever is higher."),
                ("saving-throw", "The result of a save is detailed in the effect that allowed it."),
                ("reaction", "Once you take a Reaction, you can't take another one until the start of your next turn.")):
            self.assertIn(f'"{quote}"', steps)
            self.assertIn(quote, entries[entry])
        self.assertIn('(checked by hand: no file of the app has this sentence): "you can focus on one magic item', steps)

    def test_it_touches_each_untried_thing(self):
        steps = {m[1]: m[0] for m in re.finditer(r"^## Step (\d)\..*?(?=^## |\Z)", STEPS, re.M | re.S)}
        self.assertEqual(sorted(steps), list("1234567"))
        for step, words in (("2", ["Use it", "End it"]), ("3", ["Give veiled", "Say what it is"]), ("4", ["Ask their phones", "As a group", "Watch for it"]),
                            ("5", ["Use it"]), ("6", ["Call for a save", "Reaction!", "They react", "hits", "Heal", "Give to\u2026"])):
            for word in words:
                self.assertIn(f"**{word}**", steps[step])
        self.assertIn("tools/tried.py", steps["7"])

    def test_nothing_is_pressed_before_it_can_be(self):
        """Each of these did nothing, or harm, for a DM who followed the script to the letter."""
        steps = {m[1]: flat(m[0]) for m in re.finditer(r"^## Step (\d)\..*?(?=^## |\Z)", STEPS, re.M | re.S)}
        for step, *words in (("2", "**Rolled real dice?**", "**Send my total**"), ("2", "**I prepared for this**", "**Allow it**", "**Play something**"),
                             ("4", "**Help another hero**", "**Who tries**")):
            at = [steps[step].find(w) for w in words]
            self.assertTrue(-1 not in at and at == sorted(at), f"step {step}: {words} stand at {at}")
        self.assertIn("pick that same skill", steps["4"])
        # With six foes or fewer it lists nobody a hero means to hit.
        self.assertNotRegex(steps["6"], r"\*\*Somebody else\*\* once")
        self.assertRegex(steps["6"], r"\*\*Somebody else\*\* is for a hit on a hero or an ally, or when more than six foes stand")

    def test_it_has_what_came_since(self):
        """The fight room, the foes nobody sees yet, hiding, and a part for what is new that needs no table."""
        steps = {m[1]: flat(m[0]) for m in re.finditer(r"^## Step (\d)\..*?(?=^## |\Z)", STEPS, re.M | re.S)}
        fight = steps["6"]
        at = [fight.find(w) for w in ("Players do not see the foes yet", "**Roll initiative & start**", "**A fight begins!**", "**Back to**")]
        self.assertTrue(-1 not in at and at == sorted(at), at)
        for word in ("would notice", "Roll Perception", "attacked or cast aloud"):
            self.assertIn(f"**{word}**", fight)
        new = flat(STEPS.split("## Another day")[1])
        for word in ("Make a count", "One mark more", "Turn it on", "Give an effect", "Leave it out", "Balance all", "Credits",
                     "Leave it to the save", "Not this time", "Spend one", "Legendary Resistance", "iPhone"):
            self.assertIn(word, new)

    def test_only_one_person_says_that_a_table_has_played_it(self):
        self.assertIn('Whether this was "a table has played it" is for you to say, and for nobody else.', flat(STEPS))

    def test_the_note_sheet_has_the_steps_and_three_questions(self):
        sheet = REST.split("# Where each word stands")[0]
        self.assertEqual(sorted(set(re.findall(r"^\| (\d)\.", sheet, re.M))), list("1234567"))
        self.assertEqual(len(re.findall(r"^\d\. .*\?$", sheet, re.M)), 3)
        questions = re.findall(r"^\d\. (.*\?)$", sheet, re.M)
        template = (ROOT / "docs/playtest/TEMPLATE.md").read_text(encoding="utf-8")
        self.assertEqual([q for q in questions if q not in template], [])


class TheRest(unittest.TestCase):
    def test_the_template_says_no_names_first(self):
        self.assertTrue((ROOT / "docs/playtest/TEMPLATE.md").read_text(encoding="utf-8").startswith("No names of people."))

    def test_the_launcher_finds_python_as_the_apps_own_does(self):
        run, mine = ((ROOT / p).read_bytes() for p in ("2-RUN-Toon-Anvil.bat", "docs/playtest/WHAT-WAS-TRIED.bat"))
        self.assertEqual(mine.count(b"\n"), mine.count(b"\r\n"), "Windows reads a .bat only with its own line ends")
        for a, b in ((b'set "PY="', b"if not defined PY"), (b":try\r\n", None)):
            part = run[run.index(a):run.index(b) if b else None]
            self.assertIn(part, mine)
        self.assertIn(b"tools\\tried.py %*", mine)


if __name__ == "__main__":
    unittest.main()
