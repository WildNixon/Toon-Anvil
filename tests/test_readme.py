"""The README's facts and figures, checked against what they are about.

Every number the README quoted about the gym was stale by a factor of two or
more when the coverage audit counted. A figure nobody enforces is a figure
that drifts, so the ones the README keeps are the ones a test can count from
the sources: suites, UI journeys, mutations, invariants. Scenario and check
counts change with every loop unrolled inside a scenario and are reported by
the gym itself on every run rather than written down.
"""
from __future__ import annotations

import ast
import re
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from tests._harness import ROOT   # puts tools/ on the path
import fetch_open5e

README = ROOT / "README.md"
APPGYM = ROOT / "app" / "sim" / "appgym.js"
UIFLOWS = ROOT / "app" / "sim" / "uiflows.js"
INVARIANTS = ROOT / "app" / "sim" / "invariants.js"

ENTRY = re.compile(r"^  \{\n    id: '", re.M)


def between(text: str, start: str, end: str) -> str:
    a = text.index(start)
    b = text.index(end, a)
    return text[a:b]


def counts() -> dict:
    gym = APPGYM.read_text(encoding="utf-8")
    ui = UIFLOWS.read_text(encoding="utf-8")
    inv = INVARIANTS.read_text(encoding="utf-8")
    suites = between(gym, "export const SUITES = [", "export async function runLogic")
    mutations = between(gym, "export const MUTATIONS = [", "export async function runMutations")
    flows = between(ui, "export const FLOWS = [", "export async function runFlows")
    standalone = len(re.findall(r"^  \['", between(ui, "const TABLE_FLOWS = [", "\n];"), re.M))
    return {
        "suites": len(ENTRY.findall(suites)),
        "mutations": len(ENTRY.findall(mutations)),
        "journeys": len(ENTRY.findall(flows)) + standalone,
        "invariants": len(re.findall(r"^\s+id: '", inv, re.M)),
    }


class ReadmeFigures(unittest.TestCase):
    def setUp(self):
        self.readme = README.read_text(encoding="utf-8")
        self.counts = counts()

    def quoted(self, label: str) -> int:
        """The number the README puts directly before `label`."""
        m = re.search(rf"\b(\d+) {label}\b", self.readme)
        self.assertIsNotNone(m, f"the README no longer says how many {label} there are")
        return int(m.group(1))

    def test_the_counts_are_sane(self):
        for k, v in self.counts.items():
            self.assertGreater(v, 5, f"{k}: {v} - the counter's anchors have moved")

    def test_suites(self):
        self.assertEqual(self.quoted("suites"), self.counts["suites"])

    def test_journeys(self):
        self.assertEqual(self.quoted("journeys"), self.counts["journeys"])

    def test_mutations(self):
        self.assertEqual(self.quoted("mutations"), self.counts["mutations"])

    def test_invariants(self):
        self.assertEqual(self.quoted("invariants"), self.counts["invariants"])

    def test_readme_names_the_runners(self):
        for cmd in ("python tools/gym.py", "python tools/run_tests.py", "python -m unittest discover -s tests -t ."):
            self.assertIn(cmd, self.readme, f"the README should say to run `{cmd}`")


class ReadmeFacts(unittest.TestCase):
    def setUp(self):
        self.readme = " ".join(README.read_text(encoding="utf-8").split())

    def test_the_fonts_are_the_ones_that_ship(self):
        table = between((ROOT / "ATTRIBUTION.md").read_text(encoding="utf-8"), "| Face |", "\n\n")
        faces = {row.split("|")[1].strip() for row in table.splitlines()[2:]}
        # A file is named after its face: im-fell-english-sc-400.woff2.
        shipped = {re.sub(r"(-italic)?-\d+$", "", p.stem) for p in (ROOT / "app/data/fonts").glob("*.woff2")}
        self.assertEqual({f.lower().replace("ibm ", "").replace(" ", "-") for f in faces}, shipped)
        said = between(self.readme, "**Fonts:**", ", all under")
        self.assertEqual(set(re.split(r", | and ", said.replace("**Fonts:** ", ""))), faces)

    def test_the_dms_screens_are_the_apps(self):
        app = (ROOT / "app" / "app.js").read_text(encoding="utf-8")
        modes = re.findall(r"label: '([^']+)',\s+(?:shell: 'dm'|always: true)", app)
        self.assertGreater(len(modes), 5)
        said = between(self.readme, "The DM sees", "That is navigation")
        self.assertIn(f"{dict(enumerate('zero one two three four five six seven eight nine ten'.split()))[len(modes)]} screens", said)
        self.assertEqual([m for m in modes if m not in re.split(r": |, (?:and the )?| and | for |\.", said)], [])

    def test_rebuilding_names_every_tool_that_makes_a_shipped_file(self):
        part = between(self.readme, "## Rebuilding the data", "## Development")
        order = re.findall(r"python tools/(\w+)\.py", part)
        self.assertEqual(sorted(order), ["fetch_fonts", "fetch_open5e", "fetch_sfx", "fetch_srd",
                                         "make_icons", "spell_extract", "srd_convert"])
        self.assertLess(order.index("srd_convert"), order.index("spell_extract"))


class ToolTexts(unittest.TestCase):
    def test_no_text_sends_the_reader_to_a_file_that_is_not_there(self):
        have = {p.name for d in ("", "tools", "tests") for p in (ROOT / d).glob("*.py")}
        said = {"README.md": README.read_text(encoding="utf-8")}
        for path in (ROOT / "tools").glob("*.py"):
            said[path.name] = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
        for name, text in said.items():
            self.assertEqual(set(re.findall(r"\b\w+\.py\b", text)) - have, set(), name)
        self.assertIn(" library/extracted/", said["split_pdf.py"])
        self.assertIn(" unclassified.json", said["split_pdf.py"])

    def test_the_corpus_goes_where_the_readme_says(self):
        self.assertEqual(fetch_open5e.OUT, ROOT / "library" / "corpus")

    def test_a_fetch_that_fails_does_not_hide_the_older_corpus(self):
        # serve.py reads data/corpus/ only while there is no library/corpus/.
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(fetch_open5e, "OUT", Path(td, "corpus")), \
                mock.patch.object(fetch_open5e, "print", create=True), \
                mock.patch.object(fetch_open5e, "get", side_effect=urllib.error.URLError("off")):
            self.assertEqual(fetch_open5e.main(), 1)
            self.assertFalse(Path(td, "corpus").exists())


if __name__ == "__main__":
    unittest.main()
