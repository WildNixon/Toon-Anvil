"""The two sample books of docs/PDF-HANDOFF.md are read as that page says.

Whoever lays out a book copies them, so a reader that no longer finds all of
one is a page of advice that is wrong. Both books are the project's own words.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_items import NODE, ROOT, ask

sys.path.insert(0, str(ROOT / "tools"))
import split_pdf  # noqa: E402
from extras import READ_PDF, missing  # noqa: E402

BOOKS = ROOT / "docs" / "book-template"
PAGE = ROOT / "docs" / "PDF-HANDOFF.md"
WAYS = {"subclasses.json": 5, "class.json": 1, "species.json": 1, "background.json": 1, "feat.json": 2, "spell.json": 3,
        "magic_item.json": 3, "equipment.json": 2, "monster.json": 1, "rule.json": 1}


def between(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


def sentences(part):
    """What stands in a list of the page: two of them in one line are parted by a stroke, and what is slanted is a remark."""
    rows = [ln[2:].split(" *")[0].strip() for ln in part.splitlines() if ln.startswith("- ")]
    return [s.strip() for row in rows for s in row.split(" / ")]


@unittest.skipIf(missing(READ_PDF), "the PDF packages are not installed")
class TheSampleBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.out = {}
        for name in ("player-options", "campaign"):
            out = Path(cls.tmp.name) / name
            split_pdf.split(BOOKS / f"{name}.pdf", out)
            cls.out[name] = out

    def read(self, book, file):
        return json.loads((self.out[book] / file).read_text(encoding="utf-8"))

    def test_every_kind_of_the_player_book_is_found(self):
        for file, many in WAYS.items():
            self.assertEqual(len(self.read("player-options", file)), many, file)
        got = {s["name"]: (s["class"], [f["level"] for f in s["features"]]) for s in self.read("player-options", "subclasses.json")}
        self.assertEqual(got, {
            "Ember Guard": ("fighter", [3, 3, 7, 10, 15, 18]), "Hearth Domain": ("cleric", [3, 3, 6, 17]),
            "College of Open Doors": ("bard", [3, 3, 6, 14]), "Warrior of the Bellows": ("monk", [3, 6, 11, 17]),
            "Order of the Anvil": ("cindersmith", [3, 6, 10, 14])})

    @unittest.skipUnless(NODE, "node is needed")
    def test_every_feature_is_live_and_all_of_it_is_weighed(self):
        subs = [s for s in self.read("player-options", "subclasses.json") if s["class"] != "cindersmith"]
        got = ask("""
const { suggestAll, acceptSuggestions } = await import(app + 'homebrew/mapping.js');
const { liveCount } = await import(app + 'homebrew/live.js');
const { judge } = await import(app + 'sim/judge.js');
const spells = await read('compendium/spells.json');
const out = {};
for (const sub of """ + json.dumps(subs) + """) {
  const brew = acceptSuggestions(suggestAll({ ...sub, kind: 'subclass' }, { spells }));
  const count = liveCount(brew, { spells });
  out[sub.name] = { live: count.live, of: count.features, left: count.left.map((l) => l.clause), unweighed: (await judge(brew, { campaign: 'written-1' })).left };
}
console.log(JSON.stringify(out));""", timeout=300)
        self.assertEqual(len(got), 4)
        for name, one in got.items():
            self.assertEqual(one["live"], one["of"], f"{name}: {one['left']}")
            self.assertEqual(one["unweighed"], [], name)

    @unittest.skipUnless(NODE, "node is needed")
    def test_the_campaign_comes_with_its_world(self):
        files = {k: self.read("campaign", f"{k}.json") for k in ("sections", "monster", "magic_item")}
        got = ask("""
const { reviewOf, linker, foesOn } = await import(app + 'core/adventure.js');
const f = """ + json.dumps(files) + """;
const r = await reviewOf({ sections: f.sections, monsters: f.monster, items: f.magic_item, about: {} }, { book: 'b', name: 'The Lock' });
const link = linker(r.monsters.map((m) => ({ id: m.record.id, name: m.record.name, person: m.person })));
const sluice = r.rows.find((x) => x.title === '3. The Sluice Room');
const w = r.world;
console.log(JSON.stringify({ rows: r.rows.map((x) => [x.title, x.blocks.map((b) => b.kind)]), maps: r.maps.map((m) => m.page), items: r.items.map((i) => i.record.name),
  people: r.monsters.map((m) => m.person).filter(Boolean), lacking: r.monsters.flatMap((m) => m.missing),
  factions: w.factions.map((x) => [x.name, x.aim, x.folk, x.strength, x.ties.map((t) => [t.to, t.feeling])]), regions: w.regions.map((x) => [x.name, x.terrain]),
  quests: w.quests.map((q) => [q.name, q.helps, Boolean(q.reward)]), foes: foesOn({ parts: sluice.blocks.map((b, i) => ({ id: `p${i}`, text: link(b.text) })) }).map((x) => x.count) }));""")
        rows = dict((title, kinds) for title, kinds in got["rows"])
        for room in ("1. The Harbor", "2. The Guild House", "3. The Sluice Room", "4. The Drowned Bell"):
            self.assertEqual(rows[room][0], "read", room)
        self.assertIn("side", rows["Talk: Passage to the Lock House"])
        self.assertEqual((got["maps"], got["items"], got["people"], got["lacking"]), ([8], ["Clapper of the Drowned Bell"], ["Odile Tarn", "Maud Tarn"], []))
        self.assertEqual(got["factions"], [["The Lantern Guild", "wealth", "humanoid", 3, [["The Reed Court", -1]]], ["The Reed Court", "power", "fey", 1, []]])
        self.assertEqual(got["regions"], [["Harrow Mere", "coast"], ["The Sallow Fen", "swamp"]])
        self.assertEqual(got["quests"], [["The Late Barge", "The Lantern Guild", True], ["The Missing Keeper", None, False],
                                         ["Open the Lock", "The Lantern Guild", True], ["Silence the Bell", "The Reed Court", True]])
        self.assertEqual(got["foes"][0], 3)


@unittest.skipUnless(NODE, "node is needed")
class TheSentences(unittest.TestCase):
    """Every sentence that the page promises, word for word as it stands there."""

    def test_they_are_what_their_lists_say(self):
        page = PAGE.read_text(encoding="utf-8")
        fight = sentences(between(page, "**Live, and measured in a fight**", "**How often**"))
        uses = sentences(between(page, "**How often**", "**Live, but not measured"))
        other = sentences(between(page, "**Live, but not measured in a fight**", "**Live, and counts in a talk**"))
        talk = sentences(between(page, "**Live, and counts in a talk**", "### What a social"))
        self.assertGreater(min(len(fight) - 15, len(uses) - 2, len(other) - 4, len(talk) - 4), 0)
        cases = [["fight", s] for s in fight] + [["fight", f"{fight[4]} {s}"] for s in uses] + [["other", s] for s in other] + [["talk", s] for s in talk]
        got = ask("""
const { suggestAll, acceptSuggestions } = await import(app + 'homebrew/mapping.js');
const { liveCount } = await import(app + 'homebrew/live.js');
const { inFight, spentBy } = await import(app + 'sim/ownhero.js');
const spells = await read('compendium/spells.json');
const book = { spells, mechanics: (await read('spell-mechanics.json')).mechanics };
const campaign = await read('test-campaign.json');
const out = """ + json.dumps(cases) + """.map(([list, text]) => {
  const cls = /Focus Point/.test(text) ? 'monk' : /spell save DC|Wisdom modifier/.test(text) ? 'cleric' : 'fighter';
  const b = acceptSuggestions(suggestAll({ id: 'b', name: 'Tried', class: cls, features: [{ name: 'Tried', level: 5, text }] }, { spells }));
  const rules = b.features[0].effects.filter((e) => e.type !== 'narrative_only');
  const spent = spentBy(b.features, book, campaign);
  return { list, text, live: liveCount(b, { spells }).live === 1, fight: rules.some((e) => inFight(e, spent, book, campaign)) };
});
console.log(JSON.stringify(out));""")
        for one in got:
            self.assertTrue(one["live"], f"not live: {one['text']}")
            if one["list"] != "talk":
                self.assertEqual(one["fight"], one["list"] == "fight", one["text"])


if __name__ == "__main__":
    unittest.main()
