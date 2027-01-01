"""A species, a background and a feat of the table's own: read, put right, saved, and used by a hero.

docs/DESIGN-NOT-YETS.md, BREW-H1 and BREW-H1s. FLOW and a number is a step there.
All the pages here are made up.
"""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests._harness import LiveServer, table
from tests.doors import hero_page
from tests.test_asks import BALL, cast, wizard
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_v361_pages import Door

import extras
import giving

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

PAGE = """# Puddlefolk

*Species*

Small people of the rain.

**Creature Type:** Humanoid

**Size:** Small

**Speed:** 25 feet

## Puddlefolk Traits

**Cold Blood.** You have Resistance to Cold damage.

**Wet Feet.** You leave a wet print wherever you step.
"""
PUDDLE = {"id": "puddlefolk", "kind": "species", "name": "Puddlefolk", "ruleset": "2024", "sourceFile": None, "custom": True,
          "creatureType": "Humanoid", "size": "Small", "speed": 25,
          "text": "**Creature Type:** Humanoid\n**Size:** Small\n**Speed:** 25 feet",
          "traits": [{"name": "Cold Blood", "text": "You have Resistance to Cold damage.", "effects": [{"type": "resistance", "types": ["cold"]}]}]}
HARBOUR = """# Harbour Watch

*Background*

You kept the lamp at the end of the pier.

**Ability Scores:** Strength, Dexterity, Constitution

**Feat:** Alert

**Skill Proficiencies:** Stealth and Survival

**Tool Proficiency:** Thieves' Tools

**Equipment:** *Choose A or B:* (A) Rope, 8 GP; or (B) 50 GP
"""


def feat(fid, name, category="General", rule=None, **more):
    return {"id": fid, "kind": "feat", "name": name, "ruleset": "2024", "sourceFile": None, "custom": True, "category": category, "prerequisite": None,
            "repeatable": False, "benefits": [], "text": name, "rule": {"needs": {}, "effects": [], **(rule or {})}, **more}


QUICK = feat("quick-start", "Quick Start", rule={"effects": [{"type": "initiative_bonus", "value": 1}]})
HARDY = feat("hardy", "Hardy", "Origin", rule={"effects": [{"type": "hp_bonus", "value": 9}]})
STORM = {"id": "storm-guard", "kind": "subclass", "name": "Storm Guard", "class": "fighter", "ruleset": "2024",
         "features": [{"id": "gym-thunder", "name": "Gym Thunder", "level": 3, "text": "Loud.", "effects": []}]}
GONE = "This hero's species, puddlefolk, is not among the rules here. Choose another, or open this hero where the table is."
SPECIES, BACKGROUND = "[data-choice=species] select", "[data-choice=background] select"


class Origins(Door):
    def origin(self, page, name=None):
        page.wait_for_selector(".hb-origin")
        page.crashed.clear()
        box = page.locator(".hb-origin")
        return box if name is None else box.filter(has=page.locator(f"h3:text-is('{name}')"))

    def open_page(self, *files):
        page = self.bench()
        self.drop(page, *files)
        page.locator(".hb-report button:text-is('Open the review')").first.click()
        self.origin(page)
        return page

    def build(self, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "background": "soldier", **more})
        return self.open("build")

    def labels(self, page, select):
        page.wait_for_selector(select)
        return page.locator(f"{select} option").all_text_contents()

    def pick(self, page, select, label):
        page.wait_for_selector(f"{select} option:text-is('{label}')", state="attached")
        page.locator(select).select_option(label=label)

    def kim(self):
        return self.disk("characters", "kim")

    def derived(self, page, what):
        return page.evaluate(f"async () => {{ const d = (await import('/core/store.js')).getState().derived; return {what}; }}")


class FromAPage(Origins):
    def test_a_species_file_opens_a_review(self):
        """FLOW 2 to 4: the row, the button, and a guess that is said."""
        page = self.bench()
        self.drop(page, ("puddlefolk.md", PAGE))
        self.shows(page, "Puddlefolk is a species. Look it over before it is saved.", ".hb-report")
        self.press(page, "Open the review")
        box = self.origin(page, "Puddlefolk")
        self.assertIn("species \u00b7 2024", box.inner_text())
        self.assertEqual((box.get_by_label("Name", exact=True).input_value(), box.get_by_label("Size").input_value(), box.get_by_label("Speed, in feet").input_value(),
                          box.get_by_label("Creature type").input_value()), ("Puddlefolk", "Small", "25", "Humanoid"))
        self.assertEqual(box.locator(".hb-feature summary strong").all_text_contents(), ["Cold Blood", "Wet Feet"])
        self.assertIn("resistance", box.locator(".rule-what").first.inner_text().lower())
        self.assertEqual(box.locator(".hb-guess").count(), 0)
        self.drop(page, ("slow.md", PAGE.replace("Puddlefolk", "Slowfolk").replace("**Speed:** 25 feet\n", "")))
        page.click("button[aria-label='Open the review of Slowfolk']")
        slow = self.origin(page, "Slowfolk")
        self.assertIn("No speed was found, so it says 30 feet. Put it right if it is another.", slow.inner_text())
        slow.get_by_label("Speed, in feet").fill("20")
        slow.get_by_label("Speed, in feet").blur()
        self.until(page, "() => !document.body.innerText.includes('No speed was found')")
        self.assertEqual(page.crashed, [])

    def test_a_saved_species_is_in_build(self):
        """FLOW 5, 8 and 10: the toast, the row, the picker, and the line in the library."""
        page = self.open_page(("puddlefolk.md", PAGE))
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Puddlefolk is saved. Build has it under Species.")
        self.shows(page, "It is in your library.", ".hb-report")
        self.assertEqual(page.locator(".hb-origin").count(), 0)
        self.assertIn("2 traits \u00b7 1 rule \u00b7 puddlefolk.md", page.locator(".hb-row").inner_text())
        self.assertEqual(page.locator(".hb-row .chip").first.text_content(), "Species")
        kept = self.disk("homebrew", "puddlefolk")
        self.assertNotIn('"_', json.dumps(kept))
        self.assertEqual({k: kept[k] for k in ("id", "kind", "name", "ruleset", "size", "speed", "custom")},
                         {"id": "puddlefolk", "kind": "species", "name": "Puddlefolk", "ruleset": "2024", "size": "Small", "speed": 25, "custom": True})
        self.assertTrue(kept["text"].startswith("**Creature Type:** Humanoid\n**Size:** Small\n**Speed:** 25 feet"))
        self.assertEqual(kept["traits"][1], {"name": "Wet Feet", "text": "You leave a wet print wherever you step.", "effects": []})
        page = self.build()
        names = self.labels(page, SPECIES)
        self.assertEqual((len(names), names[-1]), (11, "Puddlefolk (homebrew)"))

    def test_the_pages_of_the_corpus(self):
        """Each file of tests/homebrew that is one of the three: what its review says of it."""
        page = self.bench()
        self.drop(page, "species.html", "background.md", "background.txt", "feat.md", "feat-2014.txt", "feat-2024.txt")
        page.wait_for_function("() => document.querySelectorAll('.hb-report button').length >= 12")
        for name in ("Puddlefolk", "Ferry Keeper", "Lamp Lighter", "Door Expert", "Quick with a Broom", "Loud Sleeper"):
            page.click(f"button[aria-label='Open the review of {name}']")
        page.crashed.clear()
        old = self.origin(page, "Puddlefolk")
        self.assertIn("a species raises no score; the background does", old.inner_text())
        self.assertIn('"Ability Score Increase', '"' + old.locator(".hb-feature").first.inner_text())
        ferry = self.origin(page, "Ferry Keeper").inner_text()
        self.assertIn("This is a background of the 2014 rules: it names no abilities and no feat.", ferry)
        self.assertIn("**Feature: Free Crossing.** Ferries take you for nothing.", self.origin(page, "Ferry Keeper").get_by_label("About it, in words").input_value())
        lamp = self.origin(page, "Lamp Lighter")
        self.assertEqual(lamp.locator(".hb-picks select").evaluate_all("(all) => all.map((s) => s.value)"),
                         ["Dexterity", "Wisdom", "Charisma", "Acrobatics", "Perception"])
        self.assertIn("No feat was found. A background gives one Origin feat.", lamp.inner_text())
        door = self.origin(page, "Door Expert")
        self.assertIn("No kind was found, so it says General. A General feat needs level 4.", door.inner_text())
        self.assertEqual((door.get_by_label("A score of at least").input_value(), door.get_by_label("How high").input_value()), ("str", "13"))
        self.assertEqual(door.locator(".hb-feature").count(), 2)
        broom = self.origin(page, "Quick with a Broom")
        self.assertEqual(broom.get_by_label("Dexterity", exact=True).is_checked(), True)
        loud = self.origin(page, "Loud Sleeper")
        self.assertEqual(loud.locator(".hb-feature summary strong").all_text_contents(), ["Ability Score Increase", "Snore"])
        self.assertNotIn("No kind was found", loud.inner_text())
        self.assertTrue(loud.get_by_label("Constitution", exact=True).is_checked())
        self.assertEqual(page.crashed, [])

    @unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
    def test_a_species_from_a_pdf_book(self):
        """The row and its words are what the splitter makes of a drawn page; the desk's library is stood in for."""
        from tests import pdfs                                          # noqa: PLC0415
        import split_pdf                                                # noqa: PLC0415
        press = pdfs.Press(cols=2, title="Rain Book")
        press.words([("Rainfolk Traits", pdfs.BOLD)], size=14)
        for name, said in (("Ability Score Increase.", "Your Wisdom score increases by 2."), ("Age.", "They dry out at sixty."), ("Size.", "Your size is Small."),
                           ("Speed.", "Your base walking speed is 25 feet."), ("Damp.", "You have resistance to cold damage."), ("Languages.", "You can speak Common.")):
            press.words([(f"{name} ", pdfs.BOTH), (said, pdfs.BODY)])
        press.c.save()
        pdf = self.sandbox.dir / "rain.pdf"
        pdf.write_bytes(press.buf.getvalue())
        split_pdf.split(pdf, self.sandbox.dir / "out")
        (row,) = json.loads((self.sandbox.dir / "out" / "species.json").read_text(encoding="utf-8"))
        self.assertEqual(row["title"], "Rainfolk", "the reader of the library takes the heading without its \"Traits\"")
        page = self.open("dm-setup", role="dm")
        page.route("**/api/library", lambda r: r.fulfill(json={"inbox": [], "inboxDir": "inbox", "accepts": [], "corpus": [], "documents": [
            {"document": "rain", "contents": {"species": 1}, "subclasses": [], "other": {"species": [{"title": row["title"], "chars": row["chars"], "page": 1}]}}]}))
        page.route("**/library/extracted/rain/species.json", lambda r: r.fulfill(json=[row]))
        self.press(page, "Open library")
        page.click(".hb-library span:text-is('rain')")
        self.assertEqual(page.locator(".hb-library button:text-is('Parse')").count(), 0)
        page.click(".hb-library button:text-is('Open the review')")
        box = self.origin(page, "Rainfolk")
        self.assertEqual((box.get_by_label("Speed, in feet").input_value(), box.get_by_label("Size").input_value()), ("25", "Small"))
        self.assertEqual(box.locator(".hb-feature summary strong").all_text_contents(), ["Ability Score Increase", "Damp"])
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Rainfolk is saved.")
        self.assertEqual(self.disk("homebrew", "rainfolk")["sourceFile"], "rain.pdf")

    def test_a_book_of_an_older_reader_says_so_and_is_read_again(self):
        page = self.open("dm-setup", role="dm")
        now = {"rows": [{"title": "Rainfolk", "chars": 9, "page": 1}, {"title": "Mudfolk", "chars": 9, "page": 2}], "stale": True}
        asked = []
        full = lambda: [{"title": r["title"], "text": f"The {r['title']} dry out at sixty.", "page": r["page"]} for r in now["rows"]]        # noqa: E731
        page.route("**/api/library", lambda r: r.fulfill(json={"inbox": [], "inboxDir": "inbox", "accepts": [], "corpus": [], "documents": [
            {"document": "rain", "hash": "ab12", "stale": now["stale"], "contents": {"feat": len(now["rows"])}, "subclasses": [], "other": {"feat": now["rows"]}},
            {"document": "snow", "hash": "cd34", "stale": False, "contents": {"feat": 1}, "subclasses": [], "other": {"feat": [{"title": "Cold Hand", "chars": 9, "page": 1}]}}]}))

        def again(route):
            asked.append(route.request.post_data_json)
            now.update(rows=[{"title": "Fogfolk", "chars": 9, "page": 1}, *now["rows"]], stale=False)
            route.fulfill(json={"ok": True, "say": "Found 3 feats."})
        page.route("**/api/shelf/retry", again)
        page.route("**/library/extracted/rain/feat.json", lambda r: r.fulfill(json=full()))
        self.press(page, "Open library")
        self.shows(page, "read by an older reader", ".hb-library")
        page.click(".hb-library span:text-is('snow')")
        page.click(".hb-library span:text-is('rain')")
        self.assertEqual(page.locator(".hb-library p:text-is('Read by an older reader. Read it again.')").count(), 1)
        # Opened from an old list, a book is read anew by the server, and another entry stands at the same place.
        now["rows"] = [{"title": "Fogfolk", "chars": 9, "page": 1}, *now["rows"]]
        page.click(".hb-library button[aria-label='Read Mudfolk']")
        self.shows(page, "The book was read again, and its list is new.")
        self.assertEqual(page.get_by_text("The Rainfolk dry out").count(), 0)
        now["rows"] = now["rows"][1:]
        page.click(".hb-library button:text-is('Read it again')")
        page.wait_for_selector(".hb-library p:text-is('Read by an older reader. Read it again.')", state="detached")
        self.assertEqual(page.locator(".hb-library button[aria-label='Read Fogfolk']").count(), 1)
        self.assertEqual(asked, [{"hash": "ab12"}])
        self.assertEqual(page.get_by_text("older reader").count(), 0)
        page.click(".hb-library button[aria-label='Read Mudfolk']")
        self.shows(page, "The Mudfolk dry out at sixty.")

    def test_an_export_comes_back_as_it_was(self):
        page = self.bench()
        self.drop(page, ("quick.json", json.dumps({**QUICK, "benefits": [{"name": "Off", "text": "You are quick.", "rules": 1}],
                                                   "rule": {"needs": {"anyScore": {"dex": 13}}, "increase": {"type": "ability_increase", "abilities": ["dex"], "max": 20},
                                                            "effects": [{"type": "resistance", "types": ["fire"]}]}})))
        self.press(page, "Open the review")
        self.origin(page, "Quick Start")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Quick Start is saved. Build has it under Feats.")
        kept = self.disk("homebrew", "quick-start")
        self.assertEqual(kept["rule"], {"needs": {"anyScore": {"dex": 13}}, "increase": {"type": "ability_increase", "abilities": ["dex"], "max": 20},
                                        "effects": [{"type": "resistance", "types": ["fire"]}]})
        self.assertEqual((kept["benefits"], kept["prerequisite"]), ([{"name": "Off", "text": "You are quick.", "rules": 1}], "Level 4+; Dexterity 13+"))

    def test_a_file_of_5etools(self):
        page = self.bench()
        self.drop(page, ("mine.json", json.dumps({
            "race": [{"name": "Mossling", "size": ["S"], "speed": {"walk": 30, "swim": 20}, "creatureTypes": ["humanoid"], "entries": [{"name": "Moss Skin", "entries": ["You have {@variantrule Resistance} to Poison damage."]}]}],
            "background": [{"name": "Eel Catcher", "ability": [{"choose": {"weighted": {"from": ["str", "dex", "con"]}}}], "feats": [{"alert|XPHB": True}],
                            "skillProficiencies": [{"athletics": True, "nature": True}], "toolProficiencies": [{"navigator's tools": True}], "entries": ["You smell of it."]}],
            "feat": [{"name": "Ice Breaker", "category": "O", "entries": ["You gain the following benefits.", {"type": "entries", "name": "Crack", "entries": ["You break ice."]}]}]})))
        for name in ("Mossling", "Eel Catcher", "Ice Breaker"):
            page.click(f"button[aria-label='Open the review of {name}']")
        moss = self.origin(page, "Mossling")
        self.assertEqual((moss.get_by_label("Size").input_value(), moss.get_by_label("Speed, in feet").input_value()), ("Small", "30"))
        self.assertEqual(moss.locator(".hb-feature summary strong").all_text_contents(), ["Speed", "Moss Skin"])
        eel = self.origin(page, "Eel Catcher")
        self.assertEqual((eel.get_by_label("Feat").input_value(), eel.get_by_label("Tool").input_value()), ("Alert", "Navigator's Tools"))
        self.assertEqual(eel.locator(".hb-left").count(), 0, "all five parts are there")
        self.assertEqual(self.origin(page, "Ice Breaker").get_by_label("Kind").input_value(), "Origin")
        self.assertEqual(page.crashed, [])


class AnOldList(Origins):
    """The list on the screen is of an older reading, and the book has been read again since."""

    def shelf(self, page, now):
        """The library stands in for the server's. `now`: the rows of each list, the flags of the book, and what "Read it again" answers."""
        subs = lambda: [{"id": s["id"], "name": s["name"], "class": "paladin", "nameSource": "title", "features": 1, "pages": [1, 2]} for s in now.get("subclasses", [])]     # noqa: E731
        lists = lambda: {k: [{"title": r["title"], "chars": 9, "page": r["page"]} for r in now[k]] for k in ("spell", "magic_item", "feat") if k in now}                       # noqa: E731
        page.route("**/api/library*", lambda r: r.fulfill(json={"inbox": [], "inboxDir": "inbox", "accepts": [], "corpus": [], "reading": now.get("reading", []), "documents": [
            {"document": "rain", "hash": "ab12", "stale": now.get("stale", False), "gone": now.get("gone", False), "contents": {}, "subclasses": subs(), "other": lists()}]}))
        page.route("**/library/extracted/rain/*.json", lambda r: self.file(r, now.get(r.request.url.rsplit("/", 1)[1][:-5])))
        self.press(page, "Open library")
        page.click(".hb-library span:text-is('rain')")

    def file(self, route, rows):
        """As the server does it: a list that the book does not have is not found."""
        route.fulfill(status=404, json={"error": "Not found"}) if rows is None else route.fulfill(json=rows)

    def again(self, page, now, **then):
        page.route("**/api/shelf/retry", lambda r: (now.update(stale=False, **then), r.fulfill(json={"ok": True, "say": "Found it."})))
        page.click(".hb-library button:text-is('Read it again')")
        page.wait_for_selector(".hb-library button:text-is('Read it again')", state="detached")

    def spell(self, name, page):
        return {"title": name, "page": page, "text": f"{name}\n2nd-level evocation\nCasting Time: 1 action\nRange: 60 feet\nComponents: V, S\nDuration: 1 minute\nIt is warm."}

    def test_the_spell_maker_opens_no_other_spell(self):
        page = self.open("dm-setup", role="dm")
        kiln, slate = self.spell("Kiln Breath", 2), self.spell("Slate Rain", 3)
        now = {"spell": [kiln, slate]}
        self.shelf(page, now)
        now["spell"] = [self.spell("Reed Lantern", 1), kiln, slate]
        page.click("button[aria-label='Open Kiln Breath in the spell maker']")
        self.told(page, "The book was read again, and its list is new. Choose it there.")
        self.assertEqual(page.locator("main [data-rendered='dm-world']").count(), 0)
        page.wait_for_selector("button[aria-label='Open Reed Lantern in the spell maker']")
        page.click("button[aria-label='Open Kiln Breath in the spell maker']")
        page.wait_for_selector("main [data-rendered='dm-world']")
        self.until(page, "() => [...document.querySelectorAll('main input')].some((i) => i.value === 'Kiln Breath')")

    def test_ticks_stay_on_what_was_ticked(self):
        page = self.open("dm-setup", role="dm")
        sub = lambda n: {"id": f"oath-of-the-{n.lower()}", "name": f"Oath of the {n}", "kind": "subclass", "class": "paladin", "pages": [1, 2],                              # noqa: E731
                         "features": [{"id": n.lower(), "name": f"{n} Step", "level": 3, "text": "You step."}]}
        now = {"stale": True, "subclasses": [sub("Kiln"), sub("Slate"), sub("Mud")]}
        self.shelf(page, now)
        for n in range(3):
            page.locator(".hb-library input[type=checkbox]").nth(n).check()
        page.fill("input[data-keep=merge-name]", "Two Kilns")
        self.again(page, now, subclasses=[sub("Weir"), sub("Kiln"), sub("Slate")])
        self.told(page, "The book was read again. Oath of the Mud is not in its new list, and is no longer ticked.")
        self.shows(page, "2 selected: Oath of the Kiln + Oath of the Slate", ".hb-library")
        self.assertEqual(page.input_value("input[data-keep=merge-name]"), "Two Kilns")
        self.assertEqual([b.is_checked() for b in page.locator(".hb-library input[type=checkbox]").all()], [False, True, True])
        page.click("button:text-is('Combine 2 into one')")
        page.wait_for_selector(".hb-review")
        self.shows(page, "Oath of the Kiln, Oath of the Slate", ".hb-review")
        self.assertEqual(page.locator(".hb-review").get_by_text("Weir").count(), 0)

    def test_a_reading_that_failed_is_told_in_plain_words(self):
        page = self.open("dm-setup", role="dm")
        now = {"stale": True, "feat": [{"title": "Fog Hand", "page": 1, "text": "Fog."}]}
        self.shelf(page, now)
        page.route("**/api/shelf/retry", lambda r: r.fulfill(json={"ok": True, "error": "PdfminerException: No /Root object!", "say": "This PDF is damaged and could not be read."}))
        page.click(".hb-library button:text-is('Read it again')")
        self.told(page, "This PDF is damaged and could not be read.")
        self.assertEqual([s for s in page.evaluate("() => window.said") if "Exception" in s], [])

    def test_a_book_whose_pdf_is_gone_says_so(self):
        page = self.open("dm-setup", role="dm")
        self.shelf(page, {"gone": True, "feat": [{"title": "Fog Hand", "page": 1, "text": "Fog."}]})
        self.shows(page, "Read by an older reader. Its PDF is no longer here, so what it gave stays as it is. Drop the PDF again to have it read anew.", ".hb-library")
        self.assertEqual(page.locator(".hb-library button:text-is('Read it again')").count(), 0)

    def test_the_button_says_that_the_book_is_being_read(self):
        page = self.open("dm-setup", role="dm")
        now, held = {"stale": True, "feat": [{"title": "Fog Hand", "page": 1, "text": "Fog."}]}, []
        self.shelf(page, now)
        page.route("**/api/shelf/retry", lambda r: held.append(r))
        page.click(".hb-library button:text-is('Read it again')")
        self.came(lambda: len(held), 1)
        page.fill("input[data-keep=drop-filter]", "o")
        self.assertEqual(page.locator(".hb-library button:text-is('Read it again')").count(), 0)
        self.assertTrue(page.locator(".hb-library button:text-is('Reading it...')").is_disabled())
        now["stale"] = False
        held[0].fulfill(json={"ok": True, "say": "Found it."})
        page.wait_for_selector(".hb-library button:text-is('Reading it...')", state="detached")

    def test_an_open_review_does_not_stand_in_for_another(self):
        page = self.open("dm-setup", role="dm")
        row = lambda n, at: {"title": n, "page": at, "text": f"{n}\nYou gain the following benefits.\nDry. You stay dry."}                                               # noqa: E731
        now = {"stale": True, "feat": [row("Mud Eye", 2), row("Rain Foot", 3)]}
        self.shelf(page, now)
        page.click("button[aria-label='Open the review of Mud Eye']")
        self.origin(page, "Mud Eye").get_by_label("Name", exact=True).fill("My Own Name")
        page.locator(".hb-origin").get_by_label("Name", exact=True).blur()
        self.again(page, now, feat=[row("Barrel Born", 1), row("Mud Eye", 2), row("Rain Foot", 3)])
        page.click("button[aria-label='Open the review of Barrel Born']")
        page.wait_for_selector(".hb-origin h3:text-is('Barrel Born')")
        self.assertEqual(page.locator(".hb-origin h3").all_text_contents(), ["My Own Name", "Barrel Born"])
        # Its own row still opens the one that is open.
        page.click("button[aria-label='Open the review of Mud Eye']")
        page.wait_for_timeout(300)
        self.assertEqual(page.locator(".hb-origin").count(), 2)

    def test_a_kept_item_is_not_written_over_unasked(self):
        page = self.open("dm-setup", role="dm")
        text = "Cloak of the Quiet Gate\nWondrous item, rare\n\nThe cloak hides you at a gate."
        self.shelf(page, {"magic_item": [{"title": "Cloak of the Quiet Gate", "page": 1, "text": text}]})
        rid = "cloak-of-the-quiet-gate"
        page.click(".hb-library button:text-is('Parse')")
        self.told(page, "Saved Cloak of the Quiet Gate")
        page.click(".hb-library button:text-is('Parse')")
        self.told(page, "Cloak of the Quiet Gate is here already, just as the book has it.")
        rules = [{"type": "ac_bonus", "value": 1}]
        self.keep("custom-items", {**self.disk("custom-items", rid), "text": "What I wrote.", "effects": rules})
        page.evaluate("() => { window.confirm = (words) => { window.asked = words; return false; }; }")
        page.click(".hb-library button:text-is('Parse')")
        self.told(page, "Cloak of the Quiet Gate stays as it was.")
        self.assertIn('"Cloak of the Quiet Gate" is here already', page.evaluate("() => window.asked"))
        self.assertEqual((self.disk("custom-items", rid)["text"], self.disk("custom-items", rid)["effects"]), ("What I wrote.", rules))
        page.evaluate("() => { window.confirm = () => true; }")
        page.click(".hb-library button:text-is('Parse')")
        self.came(lambda: "hides you" in self.disk("custom-items", rid)["text"], True)
        self.assertEqual(self.disk("custom-items", rid)["effects"], rules)


class ByHand(Origins):
    def test_it_asks_what_it_is(self):
        page = self.bench()
        self.press(page, "Start from nothing")
        self.shows(page, "What is it?", ".hb-door")
        self.press(page, "A species")
        self.until(page, "() => document.activeElement.matches('.hb-origin .hb-name')")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Give it a name.")
        page.fill(".hb-origin .hb-name", "Reedfolk")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Reedfolk is saved.")
        self.assertEqual(self.disk("homebrew", "reedfolk")["traits"], [])

    def test_a_feat_by_hand_with_a_rule(self):
        page = self.bench()
        self.press(page, "Start from nothing")
        self.press(page, "A feat")
        page.fill(".hb-origin .hb-name", "Thick Hide")
        box = page.locator(".hb-origin")
        box.get_by_label("Kind").select_option("Origin")
        box.get_by_label("Constitution", exact=True).check()
        box.get_by_label("Name of the benefit").fill("Hide")
        box.get_by_label("Text", exact=True).fill("You have Resistance to Acid damage.")
        box.get_by_label("Text", exact=True).blur()
        self.shows(page, "acid", ".hb-origin .rule-what")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Thick Hide is saved. Build has it under Feats.")
        kept = self.disk("homebrew", "thick-hide")
        self.assertEqual(kept["rule"], {"needs": {}, "increase": {"type": "ability_increase", "abilities": ["con"], "max": 20}, "effects": [{"type": "resistance", "types": ["acid"]}]})
        self.assertEqual((kept["category"], kept["prerequisite"], kept["text"]), ("Origin", None, "_Hide._ You have Resistance to Acid damage."))

    def test_a_name_that_is_taken_is_refused(self):
        self.keep("homebrew", STORM)
        was = (self.sandbox.data / "homebrew" / "storm-guard.json").read_bytes()
        page = self.bench()
        for kind, name, say in (("A species", "Elf", "The rules have an Elf already. Give yours another name."),
                                ("A background", "Hunter", "The rules have a subclass called Hunter. Give yours another name."),
                                ("A feat", "Storm Guard", 'You have "Storm Guard" already, and it is a subclass. Give this one another name.')):
            with self.subTest(name):
                self.press(page, "Start from nothing")
                self.press(page, kind)
                box = page.locator(".hb-origin").last
                box.locator(".hb-name").fill(name)
                box.locator("button:text-is('Save')").click()
                self.told(page, say)
                self.until(page, "() => document.activeElement.matches('.hb-origin .hb-name')")
        self.assertEqual((self.sandbox.data / "homebrew" / "storm-guard.json").read_bytes(), was)
        self.assertEqual([p.name for p in (self.sandbox.data / "homebrew").glob("*.json")], ["storm-guard.json"])

    def test_a_subclass_does_not_go_into_a_species(self):
        """The other way round, and also when the species was saved on another screen a moment ago."""
        page = self.bench()
        self.drop(page, "reddit.md")
        name = page.locator(".hb-review .hb-name").first.input_value()
        rid = page.evaluate("async (n) => (await import('/homebrew/reader.js')).idFor(n)", name)
        self.keep("homebrew", {**PUDDLE, "id": rid, "name": name})
        page.crashed.clear()
        page.locator(".hb-review").get_by_text("Save to library", exact=True).click()
        self.told(page, f'You have "{name}" already, and it is a species. Give this one another name.')
        self.assertEqual(self.disk("homebrew", rid)["kind"], "species")

    def test_a_refused_save_keeps_what_was_typed(self):
        page = self.bench()
        self.press(page, "Start from nothing")
        self.press(page, "A background")
        page.fill(".hb-origin .hb-name", "Bell Ringer")
        page.locator(".hb-origin").get_by_label("Tool").fill("Bell rope")
        self.cut(page)
        self.press(page, "Save", ".hb-origin")
        self.told(page, words.SILENT)
        self.assertEqual((page.input_value(".hb-origin .hb-name"), page.locator(".hb-origin").get_by_label("Tool").input_value()), ("Bell Ringer", "Bell rope"))
        self.mend(page)
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Bell Ringer is saved. Build has it under Background.")


class InTheLibrary(Origins):
    def test_it_is_opened_changed_and_removed(self):
        """FLOW 10. Two screens of one DM: the second is told before it writes over the first."""
        self.keep("homebrew", PUDDLE)
        for hid, name in (("mira", "Mira"), ("tobble", "Tobble")):
            self.keep("characters", {**hero(hid, name), "species": "puddlefolk"})
        page = self.bench()
        page.click("button[aria-label='Edit Puddlefolk']")
        box = self.origin(page, "Puddlefolk")
        self.assertEqual(box.locator(".rule-what").count(), 1, "its own rule, and no new guess beside it")
        box.get_by_label("Speed, in feet").fill("35")
        self.keep("homebrew", {**PUDDLE, "about": "Changed elsewhere."})
        self.press(page, "Save", ".hb-origin")
        self.told(page, 'Not saved yet: another screen changed "Puddlefolk" too. Save again to keep what stands here.')
        self.assertEqual(self.disk("homebrew", "puddlefolk")["speed"], 25)
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Puddlefolk is saved.")
        kept = self.disk("homebrew", "puddlefolk")
        self.assertEqual((kept["speed"], kept["traits"]), (35, PUDDLE["traits"]))
        self.assertIn("**Speed:** 35 feet", kept["text"])
        page.locator(".hb-row", has_text="Puddlefolk").locator("button:text-is('Remove')").click()
        self.shows(page, "Remove Puddlefolk? Mira and Tobble have it, and their sheets lose its traits.", ".hb-leave")
        self.press(page, "Keep it")
        self.assertEqual(self.disk("homebrew", "puddlefolk")["speed"], 35)
        page.locator(".hb-row", has_text="Puddlefolk").locator("button:text-is('Remove')").click()
        self.press(page, "Remove", ".hb-leave")
        self.came(lambda: list((self.sandbox.data / "homebrew").glob("*.json")), [])
        self.assertEqual(page.crashed, [])

    def test_the_lines_of_a_background_and_a_feat(self):
        self.keep("homebrew", {"id": "pier", "kind": "background", "name": "Pier", "abilityScores": "Strength, Dexterity, Constitution", "feat": "Alert",
                               "skillProficiencies": "Insight and Religion", "toolProficiency": "", "equipment": "", "text": ""})
        self.keep("homebrew", {**QUICK, "sourceFile": "quick.md"})
        text = self.bench().locator(".hb-row").all_inner_texts()
        self.assertIn("3 abilities \u00b7 Alert \u00b7 2 skills \u00b7 by hand", text[0] + text[1])
        self.assertIn("General \u00b7 needs level 4 \u00b7 1 rule \u00b7 quick.md", text[0] + text[1])


class OnTheHero(Origins):
    def test_its_speed_size_and_trait_count(self):
        """FLOW 8."""
        self.keep("homebrew", PUDDLE)
        page = self.build()
        self.pick(page, SPECIES, "Puddlefolk (homebrew)")
        self.came(lambda: self.kim()["species"], "puddlefolk")
        self.until(page, "async () => (await import('/core/store.js')).getState().derived.speeds.walk === 25")
        self.assertEqual(self.derived(page, "[d.speeds.walk, d.resistances.map((r) => r.type || r), d.size]")[:2], [25, ["cold"]])
        self.assertIn("Cold Blood", self.derived(page, "d.features.map((f) => f.name)"))

    def test_a_background_gives_its_feat_skills_and_tool(self):
        page = self.open_page(("harbour.md", HARBOUR))
        self.assertEqual(page.locator(".hb-origin .hb-left").count(), 0, "nothing to say against it")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Harbour Watch is saved. Build has it under Background.")
        page = self.build(background=None)
        self.pick(page, BACKGROUND, "Harbour Watch (homebrew)")
        self.came(lambda: (self.kim().get("choices") or {}).get("feat:background"), "alert")
        self.until(page, "async () => (await import('/core/store.js')).getState().derived.skills.stealth.proficient")
        got = self.derived(page, "[d.skills.stealth.proficient, d.skills.survival.proficient, d.tools.map((t) => t.name), d.features.map((f) => f.name), d.choices.map((c) => c.key)]")
        self.assertEqual(got[:2], [True, True])
        self.assertIn("Thieves' Tools", got[2])
        self.assertIn("Alert", got[3])
        self.assertIn("background:increase", got[4])
        self.assertEqual(self.kim().get("skills") or [], [])

    def test_a_feat_of_your_own_is_barred_and_counts(self):
        self.keep("homebrew", QUICK)
        slot = "[data-choice='feat:fighter:4'] select"
        page = self.build(classes=[{"class": "fighter", "subclass": None, "level": 4}])
        self.assertIn("Quick Start (homebrew)", self.labels(page, slot))
        before = self.derived(page, "d.initiative.mod ?? d.initiative")
        self.pick(page, slot, "Quick Start (homebrew)")
        self.came(lambda: (self.kim().get("choices") or {}).get("feat:fighter:4"), "quick-start")
        self.until(page, "async (n) => { const d = (await import('/core/store.js')).getState().derived; return (d.initiative.mod ?? d.initiative) === n + 1; }", before)

    def test_a_missing_species_says_so_and_writes_nothing(self):
        """FLOW 9, and an own feat that gave hit points: gone, and the store as it was."""
        self.keep("homebrew", PUDDLE)
        self.keep("homebrew", HARDY)
        page = self.build(species="puddlefolk", feats=["hardy"])
        self.came(lambda: self.kim()["hp"]["max"], 37)
        self.keep("characters", {**self.kim(), "hp": {"max": 37, "current": 33, "temp": 0}})
        for f in (self.sandbox.data / "homebrew").glob("*.json"):
            f.unlink()
        page = self.open("build")
        self.shows(page, "This hero's species (puddlefolk) and feat (hardy) are not among the rules here.", ".not-here")
        self.assertEqual(self.labels(page, SPECIES)[0], "Not chosen yet")
        page = self.open("sheet")
        self.shows(page, "Hit points are left as they were until they are.", ".not-here")
        self.assertEqual(page.locator(".not-here").count(), 1)
        page.wait_for_timeout(400)
        self.assertEqual((self.kim()["hp"], self.kim()["species"]), ({"max": 37, "current": 33, "temp": 0}, "puddlefolk"))
        self.assertEqual(page.crashed, [])

    def test_a_phone_gets_it_without_a_reload(self):
        self.host()
        kim = self.seat("Kim", "kim")
        self.post("/api/table/forge", {"open": True}, token=self.dm)
        page = self.open("build", token=kim)
        self.assertNotIn("Puddlefolk (homebrew)", self.labels(page, SPECIES))
        self.assertEqual(self.put("/api/homebrew/puddlefolk", PUDDLE, token=self.dm).status, 200)
        page.wait_for_selector(f"{SPECIES} option:text-is('Puddlefolk (homebrew)')", state="attached")

    def test_a_damaged_one_is_left_out(self):
        self.keep("homebrew", PUDDLE)
        page = self.build(species="puddlefolk")
        self.assertIn("Puddlefolk (homebrew)", self.labels(page, SPECIES))
        (self.sandbox.data / "homebrew" / "puddlefolk.json").write_text("{half", encoding="utf-8")
        page = self.open("build")
        self.shows(page, GONE, ".not-here")
        self.assertNotIn("Puddlefolk (homebrew)", self.labels(page, SPECIES))

    def test_a_phone_alone_with_the_hero_and_no_homebrew(self):
        """No server behind the page: the browser's own store has the hero, and not the rules."""
        page = self.page(last="kim")
        page.add_init_script("localStorage.setItem('toonanvil.dataSource', 'local')")
        page.route("**/api/**", lambda r: r.abort())
        page.goto(f"{self.base}/#sheet")
        lone = {**hero("kim", "Kim Ironhand"), "species": "puddlefolk", "hp": {"max": 37, "current": 33, "temp": 0}}
        self.until(page, "async () => { try { return (await import('/core/db.js')).db.mode === 'local'; } catch { return false; } }")
        self.assertEqual(page.evaluate("""async (h) => { const { db } = await import('/core/db.js'); await db.put('characters', h); return db.mode; }""", lone), "local")
        page.reload()
        self.shows(page, GONE + " Hit points are left as they were until it is.", ".not-here")
        hero_page(page, "features")
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate("async () => (await (await import('/core/db.js')).db.get('characters', 'kim')).hp"), {"max": 37, "current": 33, "temp": 0})

    def test_an_own_feat_that_raises_a_score_is_not_refused(self):
        """The file as this app writes it, and the server's check of a save DC."""
        page = self.bench()
        self.press(page, "Start from nothing")
        self.press(page, "A feat")
        page.fill(".hb-origin .hb-name", "Deep Reader")
        page.locator(".hb-origin").get_by_label("Kind").select_option("Origin")
        page.locator(".hb-origin").get_by_label("Intelligence", exact=True).check()
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Deep Reader is saved.")
        path = self.sandbox.data / "homebrew" / "deep-reader.json"
        self.assertRegex(path.read_text(encoding="utf-8"), table._DC_RULES)
        self.keep("characters", wizard(level=1, best=15, choices={"feat:background": "deep-reader", "feat:background:increase": "int+1", "background:increase": "int+2,con+1"}))
        self.host()
        kim = self.seat("Kim", "kim")
        self.assertEqual(self.post("/api/events", cast("e-1", "Fireball", {**BALL, "dc": 14}), token=kim).status // 100, 2)
        rec = json.loads(path.read_text(encoding="utf-8"))
        del rec["rule"]["increase"]["type"]
        self.keep("homebrew", rec)
        self.assertEqual(self.post("/api/events", cast("e-2", "Fireball", {**BALL, "dc": 14}), token=kim).status // 100, 4, "without its type the check stays on")


RULES = """
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
const { derive } = await import(app + 'core/derive.js');
const { sources, notHere, ownOf } = await import(app + 'core/store.js');
const compendium = { srdEffects: await read('srd-effects.json') };
for (const k of ['classes', 'species', 'backgrounds', 'feats', 'equipment']) compendium[k] = await read(`compendium/${k}.json`);
const sheet = (hero, ...homebrew) => derive({ abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 }, ...hero }, sources({ compendium, homebrew }));
const say = (x) => console.log(JSON.stringify(x));
"""


@unittest.skipUnless(NODE, "node is not installed")
class TheRules(unittest.TestCase):
    """The shipped modules, with no page."""

    def rules(self, script, **names):
        return ask(RULES + "".join(f"const {k} = {json.dumps(v)};\n" for k, v in names.items()) + script)

    def test_a_general_feat_waits_for_level_4(self):
        got = self.rules("""
          const at = (level) => sheet({ classes: [{ class: 'fighter', level }], choices: { 'feat:fighter:4': 'quick-start' } }, QUICK);
          const slot = (d, key) => d.choices.find((c) => c.key === key);
          const human = sheet({ species: 'human', classes: [{ class: 'fighter', level: 3 }] }, QUICK, { ...QUICK, id: 'q2', name: 'Q2', category: 'Origin' });
          say([slot(at(4), 'feat:fighter:4').value, at(4).features.find((f) => f.id === 'feat:quick-start').effects.length,
            slot(human, 'feat:species').options.map((o) => o.key).includes('q2'), slot(human, 'feat:species').options.map((o) => o.key).includes('quick-start')]);""", QUICK=QUICK)
        self.assertEqual(got, ["quick-start", 1, True, False])

    def test_the_kinds_needs_cannot_be_dropped(self):
        style = feat("low-guard", "Low Guard", "Fighting Style", rule={"effects": [{"type": "ac_bonus", "value": 1, "needsArmor": False}]})
        boon = feat("boon-of-rain", "Boon of Rain", "Epic Boon", rule={"needs": {"level": 1}})
        four = feat("early", "Early", rule={"needs": {"level": 2}})
        got = self.rules("""
          const why = (cls, id) => { const c = sheet({ classes: [{ class: cls, level: 4 }] }, S, B, F).choices.find((x) => x.key === `feat:${cls}:4`);
            return c.blocked.find((x) => x.key === id)?.why || (c.options.some((o) => o.key === id) ? 'open' : 'not there'); };
          const { ruleOf } = await import(app + 'core/feats.js');
          const taken = sheet({ classes: [{ class: 'fighter', level: 1 }], choices: { 'fighting-style-fighter': 'low-guard' } }, S);
          const twice = sheet({ classes: [{ class: 'fighter', level: 4 }], choices: { 'fighting-style-fighter': 'low-guard', 'feat:fighter:4': 'low-guard' } }, S);
          say([why('wizard', 'low-guard'), why('fighter', 'low-guard'), why('fighter', 'boon-of-rain'), ruleOf(F).needs.level,
            sheet({ classes: [{ class: 'fighter', level: 1 }] }, S).ac, taken.ac, twice.ac]);""", S=style, B=boon, F=four)
        self.assertEqual(got[:4], ["needs the Fighting Style feature", "open", "needs level 19", 4])
        self.assertEqual([n - got[4] for n in got[5:]], [1, 1], "a style of one's own counts, and once")

    def test_a_hunter_keeps_its_features(self):
        got = self.rules("""
          const ranger = { classes: [{ class: 'ranger', level: 3, subclass: 'hunter' }] };
          const names = (d) => d.features.filter((f) => f.origin === 'Hunter 3').map((f) => f.name);
          const homebrew = [{ id: 'hunter', kind: 'background', name: 'Hunter' }];
          say([names(sheet(ranger)), names(sheet(ranger, ...homebrew)), ownOf(homebrew, 'background', compendium).length, notHere(ranger, compendium, homebrew)]);""")
        self.assertTrue(got[0])
        self.assertEqual(got[1:], [got[0], 0, []])

    def test_a_subclass_with_no_kind_still_counts(self):
        gym = {"id": "gym-storm", "name": "Storm Guard", "class": "fighter", "features": [{"name": "Gym Thunder", "level": 3, "text": "Loud.", "effects": []}]}
        got = self.rules("""
          const { buildMatrix } = await import(app + 'sim/runner.js');
          const kim = { classes: [{ class: 'fighter', level: 9, subclass: 'gym-storm' }] };
          say([sheet(kim, GYM).features.some((f) => f.name === 'Gym Thunder'), buildMatrix(sources({ compendium, homebrew: [GYM] })).filter((c) => c.kind === 'homebrew').map((c) => c.name),
            notHere(kim, compendium, [GYM]), notHere(kim, compendium, [])]);""", GYM=gym)
        self.assertEqual(got, [True, ["Storm Guard"], [], [{"what": "subclass", "id": "gym-storm"}]])

    def test_what_is_missing_and_what_is_not(self):
        got = self.rules("""
          const h = (x) => notHere({ classes: [{ class: 'Fighter', level: 1, subclass: null }], ...x }, compendium, []);
          say([h({ species: null, background: '', feats: [], choices: { 'feat:background:increase': 'str+1', 'feat:fighter:4': '', 'fighting-style-ranger': 'druidic-warrior', 'fighting-style-fighter': 'defense' } }),
            h({ background: 'pier', choices: { 'feat:background': 'x1', 'feat:fighter:4': 'x2', 'fighting-style-fighter': 'x3', 'feat:held:x4:pick-1': 'Arcana' } }).map((g) => g.id)]);""")
        self.assertEqual(got, [[], ["pier", "x1", "x2", "x3"]])


class AtTheServer(LiveServer):
    def seats(self, *heroes):
        for h in heroes:
            self.sandbox.write_record("characters", h["id"], h)
        out = self.post("/api/table/open", {"name": "DM"}).body
        self.post("/api/table/start", {}, token=out["token"])
        kim = self.post("/api/table/join", {"code": out["code"], "name": "Kim"}).body["token"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": "kim"}, token=kim).status, 200)
        return out["token"], kim

    def test_a_player_cannot_save_one(self):
        dm, kim = self.seats(hero("kim", "Kim"))
        for rec in (PUDDLE, {**PUDDLE, "id": "pier", "kind": "background"}, HARDY):
            got = self.put(f"/api/homebrew/{rec['id']}", rec, token=kim)
            self.assertEqual((got.status, "only the DM can change homebrew" in got.body["error"]), (403, True))
        self.assertEqual(self.put("/api/homebrew/puddlefolk", PUDDLE, token=dm).status, 200)
        told = self.get("/api/homebrew", token=kim).body
        self.assertEqual([{k: r[k] for k in PUDDLE} for r in told], [PUDDLE])

    def test_help_with_a_skill_or_a_tool_an_own_feat_gives(self):
        """H1s: a feat taken in a slot is kept among the choices, and was not read there."""
        dock = feat("dock-hand", "Dock Hand", rule={"effects": [{"type": "proficiency", "kind": "skill", "values": ["Athletics"]},
                                                                {"type": "proficiency", "kind": "tool", "values": ["Navigator's Tools"]}]})
        self.sandbox.write_record("homebrew", "dock-hand", dock)
        kim = {**hero("kim", "Kim"), "classes": [{"class": "fighter", "subclass": None, "level": 4}], "choices": {"feat:fighter:4": "dock-hand"}}
        _, token = self.seats(kim, hero("bob", "Bob"))
        bob = self.post("/api/table/join", {"code": table.read()["code"], "name": "Bob"}).body["token"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": "bob"}, token=bob).status, 200)

        def help_with(skill):
            return self.post("/api/give", {"act": f"act-help-{skill}", "do": "give", "key": "help", "by": "kim", "to": [{"hero": "bob"}], "choice": skill}, token=token)
        for skill, want in (("athletics", 200), ("arcana", 400)):
            got = help_with(skill)
            self.assertEqual(got.status, want, got.body)
        books = {"dock-hand": dock}
        self.assertTrue(giving.may_use(kim, "navigators-tools", books.get) or giving.may_use(kim, "navigator-s-tools", books.get))
        self.assertFalse(giving.may_use(kim, "thieves-tools", books.get))
        self.assertFalse(giving.may_know({**kim, "choices": {}}, "athletics", books.get))
        # What is chosen and is no feat brings nothing: a background's words are not this hero's.
        self.assertFalse(giving.may_know(kim, "athletics", {"dock-hand": {**dock, "kind": "background"}}.get))

    def test_an_own_species_rule_counts_in_the_bound(self):
        strong = {**PUDDLE, "traits": [{"name": "Big", "text": "", "effects": [{"type": "ability_increase", "add": {"cha": 2}, "max": 20}]}]}
        voice = feat("voice", "Voice", rule={"effects": [{"type": "ability_increase", "add": {"cha": 2}, "max": 20}]})
        books = {"puddlefolk": strong, "voice": voice}
        who = {**hero("kim", "Kim"), "species": "puddlefolk", "abilities": {"cha": 14}}
        self.assertEqual([giving.ability_mod(who, "cha"), giving.ability_mod(who, "cha", books.get),
                          giving.ability_mod({**who, "choices": {"feat:fighter:4": "voice", "feat:fighter:6": "voice"}}, "cha", books.get),
                          giving.ability_mod({**who, "abilities": {"cha": 19}, "feats": ["voice"]}, "cha", books.get)], [2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
