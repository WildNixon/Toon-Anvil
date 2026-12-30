"""A book with a class of its own: the class is read whole, the list says that it is missing, and its subclasses are measured once it is saved.

The Soot Reaver and all that is his are made up. The rows are as tools/split_pdf.py
writes them: a title is a line over its text, or one between two blank lines, and
has no mark on it.
"""
from __future__ import annotations

import json
import re
import unittest
from unittest import mock

import serve
from tests.test_balance import CARD, LIST, rules as listed
from tests.test_items import NODE
from tests.test_own_class import run
from tests.test_pdf_classes import made, named
from tests.test_v36_homebrew import Bench
from tests.test_words import setUpModule, tearDownModule  # noqa: F401
import extras

FACTS = """**Armor.** Light armor, Medium Armor

**Weapons.** Simple weapons, clubs Tools: Smith's tools

**Saving Throws.** Strength, Constitution

**Skills.** Choose two from Athletics, History,

Insight, Nature, and Survival"""
PARTS = [("Hearthblow", 1, "Once per turn, when you hit a creature with a weapon attack, the target takes an extra 1d6 fire damage."),
         ("Soot Step", 2, "Starting at 2nd level, you can hide behind smoke."),
         ("Reaver Order", 3, "When you reach 3rd level, you choose an order."),
         ("Extra Attack", 5, "Beginning at 5th level, you can attack twice, instead of once, whenever you take the Attack action on your turn."),
         ("Cold Hearth", 9, "At 9th level, you have resistance to fire damage.")]
SCORES = "When you reach 4th level, and again at 8th, 12th, 16th, and 19th level, you can increase one ability score of your choice by 2. You can't increase a score above 20."
TABLE = "| Level | Bonus | Features | Sigils Known |\n|---|---|---|---|\n" + "\n".join(
    f"| {n} | +{2 + (n - 1) // 4} | {', '.join([*(['Spellcasting'] if n == 1 else []), *(p[0] for p in PARTS if p[1] == n)]) or '-'} | {2 if n < 5 else 3 if n < 11 else 5} |" for n in range(1, 21))


def text(gap="\n", table=False, facts=FACTS, extra=()):
    """The page of the class. `gap` stands between a title and its text."""
    parts = [("Class Features", "As a soot reaver, you gain the following class features."),
             ("Quick Build", "Strength should be your highest ability score, and Constitution your next highest."),
             ("Hit Points", "Hit Dice: 1d10 per soot reaver level"), ("Proficiencies", facts),
             ("Spellcasting", "You bend smoke. The druid spell list holds what you can learn."), ("Cantrips", "You know two cantrips of your choice."),
             ("Spell Slots", "To cast one of these 1st-level spells, you spend a slot. You regain them after a long rest."),
             *[(n, t) for n, _, t in PARTS[:4]], ("Ability Score Improvement", SCORES), *extra, *[(n, t) for n, _, t in PARTS[4:]]]
    return "\n\n".join(["Soot Reaver", *([f"The Soot Reaver\n{TABLE}"] if table else []), *(f"{n}{gap}{t}" for n, t in parts)])


RECORD = {"id": "soot-reaver", "name": "Soot Reaver", "hitDie": "d10", "savingThrows": ["Strength", "Constitution"], "skillChoices": "Choose two from Athletics, History,",
          "armorTraining": "Light armor, Medium Armor", "features": [{"name": n, "level": lvl, "text": t, "page": 2} for n, lvl, t in PARTS]}
SIGILS = [{"title": n, "text": t, "of": "Soot Reaver Sigils", "class": "soot reaver", "page": 4} for n, t in (
    ("Sigil of Embers", "You have resistance to cold damage."), ("Sigil of Fog", "Pre-requisites: 3 sigil slots\n\nYou can vanish in fog."),
    ("Sigil of Coal", "Pre-requisites: 9th level\n\nYour hands glow."))]


def row(**kw):
    return {"title": "Soot Reaver", "page": 1, "text": text(**kw)}


READ = """
const got = (r, more = {}) => { const o = own.readOrigin({ kind: 'class', name: r.title, _row: r, _meta: {}, ...more });
  const f = (x) => [x.name, x.level, Boolean(x._guess)];
  return { feats: o.feats, boon: o.boon, sub: o.subclassLevel, guess: o._guess, skills: o.skills.from, weapons: o.weaponProficiencies, tools: o.toolProficiencies, armour: o.armour, die: o.hitDie,
    saves: o.savingThrows, main: o.primaryAbility, features: o.features.filter((x) => !x._list).map(f), all: o.features.map((x) => x.text).join('\\n'),
    list: o.features.filter((x) => x._list).map((x) => [x.name, x.needs, x.prerequisite]), left: (o._left || []).map((x) => x.name), warns: cls.classWarns(o) }; };
"""
NAMES = [["Spellcasting", 1, True], *[[n, lvl, False] for n, lvl, _ in PARTS]]


@unittest.skipUnless(NODE, "node is not installed")
class TheRowOfABook(unittest.TestCase):
    def read(self, script, **names):
        return run(READ + script, **names)

    def test_its_features_come_in_whichever_way_the_titles_stand(self):
        rows = {f"{gap!r} {bold} {rec}": {**row(gap=gap, facts=FACTS if bold else FACTS.replace("**", "").replace(".", ":", 1).replace("Weapons.", "Weapons:").replace("Throws.", "Throws:").replace("Skills.", "Skills:")),
                                          **({"record": RECORD} if rec else {})} for gap in ("\n", "\n\n") for bold in (True, False) for rec in (True, False)}
        got = self.read("say(Object.fromEntries(Object.entries(ROWS).map(([k, r]) => [k, got(r)])));", ROWS=rows)
        for how, o in got.items():
            with self.subTest(how):
                # Hearthblow does not say its level. The splitter knew it, and without that it is a guess.
                self.assertEqual(o["features"], [[n, lvl, g or (n == "Hearthblow" and how.endswith("False"))] for n, lvl, g in NAMES])
                self.assertEqual((o["die"], o["saves"], o["armour"]), (10, ["str", "con"], ["Light", "Medium"]))
                self.assertEqual((o["skills"], o["weapons"], o["tools"]), (["Athletics", "History", "Insight", "Nature", "Survival"], "Simple weapons, clubs", "Smith's tools"))
                self.assertEqual((o["feats"], o["boon"], o["sub"]), ([4, 8, 12, 16, 19], False, 3))
                self.assertEqual(o["guess"].get("feats"), None)
                self.assertEqual((o["main"], o["guess"].get("primaryAbility"), o["guess"].get("subclassLevel")), ("Strength", True, True))
                self.assertIn("Cantrips. You know two cantrips", o["all"])

    def test_a_feature_the_splitter_told_and_the_page_hides_is_added_once(self):
        # A bold name in the text of the one before it, and one of which the page has no title at all.
        more = [{"name": "Kiln Heart", "level": 6, "text": "At 6th level, you do not sleep.", "page": 2}, {"name": "Last Ember", "level": 20, "text": "You burn for ever.", "page": 3}]
        page = row()
        page["text"] = page["text"].replace("\n\nAbility Score Improvement", "\n\n**Kiln Heart.** At 6th level, you do not sleep.\n\nAbility Score Improvement")
        o = self.read("say(got(R));", R={**page, "record": {**RECORD, "features": [*RECORD["features"], *more]}})
        self.assertEqual(o["features"], sorted([*NAMES, ["Kiln Heart", 6, False], ["Last Ember", 20, False]], key=lambda f: f[1]))
        self.assertEqual(o["all"].count("you do not sleep"), 1)

    def test_the_marked_page_and_the_broken_line_are_as_before(self):
        got = self.read("""const { fromBookPart } = await import(app + 'homebrew/blocks.js');
          say([fromBookPart('## Soot Step\\nYou hide.'), fromBookPart('You gain the ability to\\nhide in smoke.'), fromBookPart('Light Armor, Medium\\nSoot = 8 + 2'),
            fromBookPart('Soot Step\\n\\nBrass\\n\\nIron\\n\\nYou hide in the smoke of your own fire until the morning.')?.map((b) => [b.t, b.text])]);""")
        self.assertEqual(got[:3], [None, None, None])
        self.assertEqual([t for t, _ in got[3]], ["p", "h", "h", "p"], "of a run of names only what stands right over the text is a title")

    def test_a_people_of_a_book_keeps_its_traits_too(self):
        text = "**Size.** Small\n\n**Speed.** 25 feet\n\nSoot Lungs\nYou can hold your breath for an hour.\n\nWarm Hide\nYou have resistance to cold damage."
        got = run("const o = own.readOrigin({ kind: 'species', name: 'Kilnfolk', _row: { title: 'Kilnfolk', text: T }, _meta: {} }); say([o.size, o.speed, o.features.map((f) => f.name), o.about]);", T=text)
        self.assertEqual(got, ["Small", 25, ["Soot Lungs", "Warm Hide"], ""])

    def test_what_lies_beside_it_in_the_book(self):
        o = self.read("say(got(R, { _options: O, _begins: 2 }));", R={**row(table=True), "record": RECORD}, O=SIGILS)
        self.assertEqual(o["list"], [["Sigil of Embers", None, ""], ["Sigil of Fog", None, "3 sigil slots"], ["Sigil of Coal", 9, ""]])
        self.assertEqual((o["sub"], o["guess"].get("subclassLevel")), (2, True))
        self.assertNotIn("Nothing was found to choose from", " ".join(o["warns"]))
        # With no table nobody says how many a hero knows, so there is no list, and that is said.
        o = self.read("say(got(R, { _options: O, _begins: 7 }));", R=row(), O=SIGILS)
        self.assertEqual((o["list"], o["sub"]), ([], 3))
        self.assertIn("The book has 3 more to choose from under Soot Reaver Sigils, and they are in no list here", " ".join(o["warns"]))

    def test_the_levels_of_the_feats_in_words(self):
        said = ["When you reach fourth level, and again at eighth and twelfth level, you can raise a score by 2, to 20 at most.",
                "At level 4, and again at levels 8, 12 and 16, you gain a feat.", "At 4th level you gain a feat."]
        got = self.read("say(SAID.map((s) => { const o = got({ title: 'Soot Reaver', text: `Hit Points\\nHit Dice: 1d8\\n\\nAbility Score Improvement\\n${s}` }); return [o.feats, Boolean(o.guess.feats)]; }));", SAID=said)
        self.assertEqual(got, [[[4, 8, 12], False], [[4, 8, 12, 16], False], [[4, 8, 12, 16], True]])

    def test_a_page_with_no_feature_says_so_first(self):
        o = self.read("say(got(R));", R={"title": "Soot Reaver", "text": "**Armor.** None\n\n**Saving Throws.** Strength, Wisdom\n\nIt rains."})
        self.assertEqual(o["features"], [])
        self.assertTrue(o["warns"][0].startswith("No feature was found on this page."))
        self.assertIn("does not name its main ability", " ".join(o["warns"]))

    def test_a_feat_that_is_gained_again_counts_from_its_own_level(self):
        """As the rules of 2024 say it: the level is in the title, and the text tells only the later ones."""
        again = "You gain the feat of your choice. You gain this feature again at Soot Reaver levels 8, 12, and 16."
        title = "Ability Score Improvement"
        rows = [{"text": f"Level 4: {title}\n{again}\n\nLevel 19: Epic Boon\nYou gain a boon."}, {"text": f"{title}\n{again}", "record": {"features": [{"name": title, "level": 4, "text": again}]}},
                {"text": f"{title}\nAt 4th level, you gain a feat. You gain it again at 8th and 12th level."}, {"text": f"{title}\n{again}"}, {"text": f"{title}\n{SCORES}"}]
        got = self.read("say(ROWS.map((r) => { const o = got({ title: 'Soot Reaver', ...r }); return [o.feats, Boolean(o.guess.feats), o.boon]; }));",
                        ROWS=[{**r, "text": f"Hit Points\nHit Dice: 1d8\n\n{r['text']}"} for r in rows])
        self.assertEqual(got, [[[4, 8, 12, 16], False, True], [[4, 8, 12, 16], False, False], [[4, 8, 12], False, False], [[4, 8, 12, 16], True, False], [[4, 8, 12, 16, 19], False, False]])

    def test_a_thing_to_choose_is_in_one_list(self):
        both = "\n".join(["| Level | Features | Sigils Known | Greater Sigils Known |", "|---|---|---|---|", *(f"| {n} | {'Hearthblow' if n == 1 else '-'} | {2 + n // 5} | {1 + n // 9} |" for n in range(1, 21))])
        head = f"Soot Reaver\n\nThe Soot Reaver\n{both}\n\nHit Points\nHit Dice: 1d8\n\nHearthblow\nYou burn at once."
        small, great = [f"Dim Mark {x}" for x in "ABC"], [f"Tall Mark {x}" for x in "ABC"]
        beside = [{"title": n, "text": "It glows.", "of": of, "class": "soot reaver"} for of, names in (("Glass Sigils", small), ("Greater Sigils", great)) for n in names]
        page = head + "".join(f"\n\n{of}\n\n" + "\n\n".join(f"**{n}.** It glows in the dark until the morning comes." for n in names) for of, names in (("Glass Sigils", small), ("Greater Sigils", great)))
        for how, r, options in (("beside it", head, beside), ("on the page", page, [])):
            with self.subTest(how):
                got = self.read("""const o = own.readOrigin({ kind: 'class', name: 'Soot Reaver', _row: { title: 'Soot Reaver', text: T }, _options: O, _meta: {} });
                  say(o.lists.map((l) => [l.name, o.features.filter((f) => f._list === l.uid).map((f) => f.name)]));""", T=r, O=options)
                self.assertEqual(got, [["Sigil", small], ["Greater Sigil", great]])

    STANCES = ("Hearthblow\nAt 1st level, you burn.\n\nSoot Stance\nAt 2nd level, you learn a stance. {}\n\nCold Stance\nYou have resistance to cold damage.\n\n"
               "Iron Stance\nWhile you are wearing armor, you gain a +1 bonus to AC. At 11th level, it is +2.\n\nLast Ember\nAt 5th level, you do not sleep.")

    def stances(self, words, before="", **kw):
        return self.read("""const { isOn } = await import(app + 'homebrew/mapping.js'); const o = own.readOrigin({ kind: 'class', name: R.title, _row: R, _meta: {} });
          say({ ...got(R), on: o.features.flatMap((f) => (f.suggestions || []).filter((s) => isOn(s)).map((s) => s.effect.type)) });""",
                         R={"title": "Soot Reaver", "text": f"{before}Hit Points\nHit Dice: 1d8\n\n{self.STANCES.format(words)}", **kw})

    def test_what_a_hero_picks_one_of_is_no_feature_of_every_hero(self):
        for words in ("Choose one of the following stances.", "Choose one of the following options. You can't take one more than once.", "Choose one.", "You gain one of the following benefits of your choice.",
                      "Choose one of the stances described below:"):
            with self.subTest(words):
                o = self.stances(words)
                self.assertEqual([f[0] for f in o["features"]], ["Hearthblow", "Soot Stance", "Last Ember"])
                self.assertIn("**Cold Stance.** You have resistance to cold damage.", o["all"])
                self.assertIn("Cold Stance and Iron Stance. The page does not say where the choices end.", " ".join(o["warns"]))
                self.assertEqual(o["on"], [], "no rule of a stance counts for a hero who did not pick it")
        # The table names the features, so there is nothing to ask.
        table = "| Level | Features |\n|---|---|\n" + "\n".join(f"| {n} | {({1: 'Hearthblow', 2: 'Soot Stance', 5: 'Last Ember'}).get(n, '-')} |" for n in range(1, 21))
        o = self.stances("Choose one of the following stances.", before=f"The Soot Reaver\n{table}\n\n")
        self.assertEqual(([f[0] for f in o["features"]], o["left"]), (["Hearthblow", "Soot Stance", "Last Ember"], []))
        self.assertNotIn("where the choices end", " ".join(o["warns"]))

    def test_a_choice_that_names_its_own_takes_nothing_from_below(self):
        for words in ("Choose one of the following skills: Arcana, History, or Nature.", "Choose a creature whose Hit Points are below 10.", "You can reroll one of these dice.", "Choose a creature. It burns until the end of the following turn.",
                      "Choose one of the following orders, each told at the end of the class."):
            with self.subTest(words):
                self.assertEqual({f[0] for f in self.stances(words)["features"]}, {"Hearthblow", "Soot Stance", "Cold Stance", "Iron Stance", "Last Ember"})
        # And what the splitter knows as a feature is one.
        o = self.stances("Choose one of the following stances.", record={"features": [{"name": "Iron Stance", "level": 3, "text": "You gain a +1 bonus to AC."}]})
        self.assertEqual({f[0] for f in o["features"]}, {"Hearthblow", "Soot Stance", "Iron Stance", "Last Ember"})

    def test_a_people_that_picks_a_legacy_has_not_all_of_them(self):
        parts = [("Soot Lungs", "You can hold your breath for an hour."), ("Kiln Legacy", "Choose one of the following legacies."), ("Frost", "You have resistance to cold damage."), ("Coal", "You have resistance to fire damage.")]
        for form in ("{}\n{}", "**{}.** {}"):
            with self.subTest(form):
                text = "\n\n".join(["**Size.** Small", "**Speed.** 25 feet", *(form.format(*p) for p in parts)])
                got = run("""const { isOn } = await import(app + 'homebrew/mapping.js'); const o = own.readOrigin({ kind: 'species', name: 'Kilnfolk', _row: { title: 'Kilnfolk', text: T }, _meta: {} });
                  say([o.features.map((f) => f.name), o.features.flatMap((f) => f.suggestions.filter((s) => isOn(s))).length, own.originWarns(o, {}), o.features.at(-1).text]);""", T=text)
                self.assertEqual(got[1], 0)
                self.assertEqual(got[0][-1], "Kiln Legacy")
                self.assertIn("**Frost.** You have resistance to cold damage.\n\n**Coal.**", got[3])
                self.assertIn("Frost and Coal", " ".join(got[2]))

    def test_two_classes_in_one_text_are_told_of(self):
        two = text().replace("\n\nCold Hearth", "\n\nTar Singer\n\nHit Points\nHit Dice: 1d6 per tar singer level\n\nCold Hearth")
        o = self.read("say(ROWS.map((r) => got(r).warns[0]));", ROWS=[{**row(), "text": two}, row()])
        self.assertIn("Two classes seem to stand in this text: Soot Reaver and Tar Singer.", o[0])
        self.assertNotIn("Two classes", o[1])

    def test_a_long_page_without_a_full_stop_is_read_at_once(self):
        """Each took a second and more, and four times as long for twice as much."""
        got = self.read("""say(WORDS.map((w) => { const text = `Hit Points\nHit Dice: 1d8\n\nHearthblow\n${w.repeat(Math.ceil(160000 / w.length))}`; const from = performance.now(); got({ title: 'Soot Reaver', text }); return performance.now() - from; }));""",
                        WORDS=["a", "coal, ", "coal and rest ", "cast and spend ", "choose one of the following "])
        self.assertLess(max(got), 3000, got)

    @unittest.skipIf(extras.missing(extras.WRITE_PDF), "no PDF can be made here")
    def test_a_class_out_of_a_pdf(self):
        """From the ink to the bench: the class of LIB-16, which has no table."""
        from tests.pdf_kinds import Sheet                                           # noqa: PLC0415
        from tests.pdfs import nth                                                  # noqa: PLC0415
        p = Sheet(405, size=11, edge=60)
        p.title("Gutter Sage", 26)
        p.title("Class Features", 20)
        p.text("As a gutter sage, you gain the following class features.")
        p.title("Hit Points", 15)
        p.field("Hit Dice:", "1d8 per gutter sage level")
        p.title("Proficiencies", 14)
        p.field("Armor:", "Light armor")
        p.field("Saving Throws:", "Dexterity, Charisma")
        p.field("Skills:", "Choose four from Insight, Medicine and Stealth")
        want = [("Lamp Oil", 1), ("Steady Flame", 2), ("Bright Hour", 3), ("Carry the Dark", 5), ("Unspilled", 9)]
        for name, level in want:
            p.title(name, 16)
            p.text(f"Beginning at {nth(level)} level, you learn a new way. " + p.w.rule())
        got = made(p)
        self.assertEqual(named(got, "class"), ["Gutter Sage"])
        o = self.read("say(got(R));", R=got["files"]["class"][0])
        self.assertEqual([f[:2] for f in o["features"]], [list(w) for w in want])


@unittest.skipUnless(NODE, "node is not installed")
class TheClassOfAPage(unittest.TestCase):
    def read(self, title, head, body="After Action Surge or Second Wind your fists glow. A fighter likes it."):
        page = f"# {title}\n{head}\n\n### Hot Hands\nAt 3rd level, you gain a warm grip. {body}\n### Hotter\nAt 7th level, you can burn.\n"
        return run("const b = understand(fromMarkdown(P), {})[0].brew; say([b.class, b._classSure, b._otherClass || b._named || null]);", P=page)

    def test_a_class_that_is_named_counts_for_more_than_a_guess(self):
        for title, head in (("Ash Walk", "An archetype for the Reaver class"), ("Ash Walk (Reaver Subclass)", ""), ("Reaver Archetype: Ash Walk", "")):
            with self.subTest(title=title, head=head):
                self.assertEqual(self.read(title, head), [None, False, "Reaver"])

    def test_a_word_before_archetype_may_only_say_what_sort_it_is(self):
        """The guess stays a guess and the word is told of. That the text counts levels of it makes it a class."""
        for head, name in (("Reaver archetype", "Reaver"), ("A Dark Fantasy Subclass", "Dark Fantasy"), ("A Gothic Horror Archetype", "Gothic Horror"), ("Feywild Subclass", "Feywild"), ("Level Three Subclass", "Level Three"), ("A Strength-Based Subclass", "Strength-Based")):
            with self.subTest(head):
                self.assertEqual(self.read("Ash Walk", head), ["fighter", False, name])
        self.assertEqual(self.read("Ash Walk", "Reaver archetype", "A fighter with Second Wind and Action Surge likes it. It has as many as your Reaver level."), [None, False, "Reaver"])
        # The page's own name in another spelling is no class either.
        for title, head in (("Bladedancer", "The Blade Dancer Subclass"), ("Ash Walk", "An Ash Walker Subclass")):
            with self.subTest(title):
                self.assertEqual(self.read(title, head), ["fighter", False, None])

    def test_and_what_names_none_changes_nothing(self):
        for title, head, want in (("Ash Walk", "", ["fighter", False, None]), ("Gloomblade", "The Gloomblade subclass is grim.", ["fighter", False, None]), ("Ash Walk", "Martial Archetype", ["fighter", True, None]),
                                  ("Ash Walk", "A New Homebrew Subclass", ["fighter", False, None]), ("Ash Walk", "A Fighter Archetype", ["fighter", True, None]), ("Ash Walk", "Roguish Archetype", ["rogue", True, None])):
            with self.subTest(title=title, head=head):
                self.assertEqual(self.read(title, head), want)


@unittest.skipUnless(NODE, "node is not installed")
class TheListWithoutIt(unittest.TestCase):
    def test_who_waits_for_a_class_and_who_took_its_place(self):
        got = listed("""
const lone = (id, more = {}) => ({ ...brew(id, null, [plate(13)]), _otherClass: 'Soot Reaver', ...more });
const run = b.makeRun({ openLanes: () => [{ measure: async () => { throw new Error('none'); }, close() {} }], siblings: SIBLING, cache: kept() });
run.add([item(lone('a'), { doc: 'One', where: 'book:1' }), item(lone('b'), { doc: 'One', where: 'book:2' }), item(lone('a'), { doc: 'Two', where: 'book:3' }), item(brew('c', null, [plate(13)])), item(lone('d', { features: [] }))]);
out.missing = b.missingClasses(run.items).map((m) => [m.name, m.doc, m.items.map((x) => x.id)]);
run.add([item({ ...lone('a'), class: 'fighter', _otherClass: undefined }, { doc: 'One', where: 'book:1' })]);
out.after = [b.missingClasses(run.items).map((m) => [m.doc, m.items.length]), run.items.filter((x) => x.id === 'a').map((x) => [x.doc, x.status])];
out.same = ['Soot Reaver', 'The Soot Reaver', 'soot reaver', 'Soot', ''].map((n) => b.isThatClass(n, { id: 'soot-reaver', name: 'Soot Reaver' }));
// One comparison for the button that opens the class and for what waits for it.
out.one = [['The Soot Reaver', 'soot reaver'], ['King\u2019s Hand', "king's hand"], ['Soot-Reaver', 'soot reaver'], ['\u00c9lan', 'e\u0301lan'], ['Soot Reaver', 'soot']]
  .map(([name, said]) => { const h = { kind: 'class', id: `x-${name.length}`, name, features: [] }; return [b.isThatClass(said, h), Boolean(b.ownClassOf(said, [h]))]; });
out.called = [["King'S Hand"], ["king's hand"], ['\u00e9Lan Kr\u00e4He'], ['\u00e9lan kr\u00e4he'], ['soot-reaver', [{ title: 'The Soot Reaver' }]], ["D'Artagnan"]].map((x) => b.classTitle(...x));
const result = answer(0, [{ at, from: 13, to: 12 }], 0.3);
const sure = { ...item(brew('e', 'fighter', [plate(13)])), status: 'done', result };
const guess = { ...sure, brew: { ...sure.brew, _classSure: false, _was: { class: 'fighter' } } };
out.keep = [b.inKeepAll(sure), b.inKeepAll(guess), b.inKeepAll({ ...guess, brew: { ...guess.brew, _was: { class: 'rogue' } } }), b.doubtsOf(guess)];
""")
        self.assertEqual(got["one"], [[True, True]] * 4 + [[False, False]])
        self.assertEqual(got["called"], ["King's Hand", "King's Hand", "Élan Krähe", "Élan Krähe", "Soot Reaver", "D'Artagnan"])
        self.assertEqual(got["missing"], [["Soot Reaver", "One", ["a", "b"]], ["Soot Reaver", "Two", ["a"]]])
        self.assertEqual(got["after"], [[["One", 1], ["Two", 1]], [["Two", "cannot"], ["One", "waits"]]])
        self.assertEqual(got["same"], [True, True, True, False, False])
        self.assertEqual(got["keep"], [True, False, True, ["Its class is a guess from the words on the page."]])


def order(name, dice):
    return {"id": name.lower().replace(" ", "-"), "name": name, "class": "soot reaver", "classSource": "chapter", "kind": "subclass", "ruleset": "2014", "pages": [3, 4],
            "source": {"document": "Cinder Almanac"}, "features": [
                {"id": f"{name[:3].lower()}-{lvl}", "level": lvl, "name": f"{name} {lvl}", "mappingStatus": "unmapped", "effects": [], "text": f"When you hit a creature with a weapon attack, the target takes an extra {dice} fire damage."}
                for lvl in (3, 7)]}


class FromTheBookToTheFights(Bench):
    """The real server with a book on its shelf, the real reader, and the real campaigns."""

    def setUp(self):
        super().setUp()
        self.shelf = self.sandbox.data.parent / "extracted"
        moved = mock.patch.object(serve, "EXTRACTED", self.shelf)
        moved.start()
        self.addCleanup(moved.stop)

    def book(self, name="Cinder Almanac", whole=True, more=(), title="Soot Reaver", called="soot reaver"):
        folder = self.shelf / name
        folder.mkdir(parents=True)
        subs = [*({**order(n, "1d6"), "class": called} for n in ("Order of Ash", "Order of Clinker")), *more]
        files = {"subclasses": subs, "_report": {"file": f"{name}.pdf", "pages": 4, "splitter": 99, "subclasses": [
            {"id": s["id"], "name": s["name"], "class": s["class"], "features": len(s["features"]), "pages": s["pages"]} for s in subs]}}
        if whole:
            files.update({"class": [{**row(table=True), "title": title, "chars": 900, "record": RECORD}], "class_options": SIGILS})
        for kind, rows in files.items():
            (folder / f"{kind}.json").write_text(json.dumps(rows), encoding="utf-8")

    def bench(self):
        page = self.page(role="dm", last="kim")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#dm-setup")
        page.wait_for_selector(".hb-drop")
        self.press(page, "Open library")
        self.shows(page, "From your PDFs", ".hb-library")
        return page

    def test_from_the_library_to_the_class_to_its_subclasses(self):
        self.book()
        page = self.bench()
        page.click("button[aria-label='Balance all in Cinder Almanac']")
        self.shows(page, "2 subclasses are for the Soot Reaver, a class the app does not have. They were not measured.", f"{LIST} .hb-noclass")
        self.shows(page, "The book has this class. Look it over and save it first.", LIST)
        self.press(page, "Open the review of Soot Reaver", LIST)
        page.wait_for_selector(".hb-origin")
        said = page.inner_text(".hb-origin")
        for words in ("Hearthblow", "Extra Attack", "Sigil of Fog"):
            self.assertIn(words, said)
        self.assertNotIn("No feature was found on this page", said)
        # Nothing saves it by itself.
        self.assertFalse((self.sandbox.data / "homebrew" / "soot-reaver.json").exists())
        page.locator(".hb-origin").get_by_role("button", name=re.compile("^Save")).first.click()
        self.shows(page, "2 subclasses waited for it: Order of Ash and Order of Clinker. They can be measured now.", CARD)
        self.assertEqual([f["name"] for f in self.disk("homebrew", "soot-reaver")["features"]][:2], ["Spellcasting", "Hearthblow"])
        self.press(page, "Balance its 2 subclasses", CARD)
        self.until(page, "() => /Measured: 2 of 2/.test(document.querySelector('.hb-balance')?.innerText || '')", timeout=120)
        said = page.inner_text(LIST)
        self.assertIn("Balance: the subclasses of Soot Reaver", said)
        self.assertEqual((page.locator(f"{LIST} .hb-noclass").count(), page.locator(CARD).count()), (0, 0))
        page.evaluate(f"document.querySelectorAll('{LIST} details').forEach((d) => {{ d.open = true; }})")
        said = page.inner_text(LIST)
        self.assertIn("Order of Ash", said)
        self.assertRegex(said, r"Measured against \w+ \(")
        self.assertNotIn("Cannot be measured", said)
        self.assertNotRegex(said, r"undefined|\[object|\bnull\b|NaN")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 390)
        self.assertEqual(page.crashed, [])

    def test_a_title_that_is_set_another_way_and_a_not_now(self):
        """The class is "The King’s Hand" in its title and "king's hand" in its subclasses, and the card is put off."""
        self.book(title="The King\u2019s Hand", called="king's hand")
        page = self.bench()
        page.click("button[aria-label='Balance all in Cinder Almanac']")
        self.shows(page, "2 subclasses are for the King\u2019s Hand, a class the app does not have.", f"{LIST} .hb-noclass")
        self.assertNotIn("'S", page.inner_text(LIST))
        page.locator(LIST).get_by_role("button", name="Open the review of King\u2019s Hand").click()
        page.wait_for_selector(".hb-origin")
        page.locator(".hb-origin").get_by_role("button", name=re.compile("^Save")).first.click()
        self.shows(page, "2 subclasses waited for it", CARD)
        self.press(page, "Not now", CARD)
        self.shows(page, "The King\u2019s Hand is saved. 2 subclasses waited for it and can be measured now.", f"{LIST} .hb-noclass")
        self.assertNotIn("does not have", page.inner_text(f"{LIST} .hb-noclass"))
        self.press(page, "Balance its 2 subclasses", LIST)
        self.until(page, "() => /Measured: 2 of 2/.test(document.querySelector('.hb-balance')?.innerText || '') && !document.querySelector('.hb-noclass')", timeout=120)
        self.assertEqual(page.crashed, [])

    def test_a_page_with_a_doubtful_name_is_for_that_class_once_it_is_saved(self):
        self.book()
        page = self.bench()
        self.drop_page(page, """<html><body><h1>Ash Walk</h1><p>Soot Reaver Archetype</p><h3>Hot Hands</h3><p>At 3rd level, after Action Surge or Second Wind your fists glow. A fighter likes it.</p>
          <h3>Hotter</h3><p>At 7th level, you can burn.</p></body></html>""")
        page.wait_for_selector(".hb-review")
        self.shows(page, 'The page also calls it a subclass or archetype of "Soot Reaver".', ".hb-review")
        self.assertEqual(page.input_value(".hb-review .hb-class"), "fighter")
        page.click("button[aria-label='Balance all in Cinder Almanac']")
        self.press(page, "Open the review of Soot Reaver", LIST)
        page.wait_for_selector(".hb-origin")
        page.locator(".hb-origin").get_by_role("button", name=re.compile("^Save")).first.click()
        self.shows(page, "3 subclasses waited for it", CARD)
        self.assertEqual(page.input_value(".hb-review .hb-class"), "soot-reaver")
        self.assertNotIn("The page also calls it", page.inner_text(".hb-review"))
        self.assertEqual(page.crashed, [])

    def test_the_card_of_a_new_book_shows_the_class_first(self):
        self.book("Old Almanac", whole=False)
        page = self.bench()                       # a shelf that was there is no news
        self.book(more=[{**order("Order of Steel", "1d6"), "class": "fighter"}])
        self.press(page, "Hide library")
        self.press(page, "Open library")
        self.shows(page, "This book brings the class Soot Reaver. Its 2 subclasses can be measured once it is saved.", CARD)
        self.assertEqual(page.locator(f"{CARD} button").all_inner_texts(), ["See the class", "Balance the other one", "Not now"])
        self.press(page, "See the class", CARD)
        page.wait_for_selector(".hb-origin")
        self.assertEqual(page.input_value(".hb-origin .hb-name"), "Soot Reaver")
        self.assertEqual((page.locator(LIST).count(), page.locator(CARD).count()), (0, 0))

    def test_a_book_of_several_classes_has_one_sentence_and_one_button(self):
        self.book("Old Almanac", whole=False)
        page = self.bench()
        self.book(more=[{**order("Order of Tar", "1d6"), "class": "tar singer"}])
        whole = self.shelf / "Cinder Almanac" / "class.json"
        whole.write_text(json.dumps([*json.loads(whole.read_text(encoding="utf-8")), {**row(), "title": "Tar Singer"}]), encoding="utf-8")
        self.press(page, "Hide library")
        self.press(page, "Open library")
        self.shows(page, "This book brings 2 classes: Soot Reaver and Tar Singer. Their 3 subclasses can be measured once they are saved.", CARD)
        self.assertEqual(page.locator(f"{CARD} button").all_inner_texts(), ["See the classes", "Not now"])
        self.press(page, "See the classes", CARD)
        self.shows(page, "Whole classes (2)", ".hb-library")

    def test_a_book_without_the_class_offers_to_make_it(self):
        self.book(whole=False)
        page = self.bench()
        page.click("button[aria-label='Balance all in Cinder Almanac']")
        self.shows(page, "The class is not in this book. Drop the file that has it, or make it yourself.", LIST)
        self.press(page, "Make the class Soot Reaver", LIST)
        page.wait_for_selector(".hb-origin")
        self.assertEqual(page.input_value(".hb-origin .hb-name"), "Soot Reaver")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
