"""From a book to an evening: docs/ACTION-PLAN-BOOK-TO-TABLE.md.

Every sentence and every name in here is made up for these tests.
"""
from __future__ import annotations

import io
import json
import unittest
from unittest import mock

import serve
import table
import tests.test_v361_adventure as adventure
from extras import missing
from tests._harness import LiveServer
from tests.test_items import NODE, ask

setUpModule, tearDownModule = adventure.setUpModule, adventure.tearDownModule

# A small adventure with everything in it that went wrong with a big one.
text, part, beast = adventure.text, adventure.part, adventure.beast
GLASS = {
    "sections.json": [
        part("intro", "Introduction", 1, text("An adventure for four characters of 3rd level. The Warden of the City of Bells, Osric Vane, asks the characters to find the lost seal. He pays 200 gp.")),
        part("one", "Chapter 1: The City of Bells", 3, text("The City of Bells lies on a cold lake.\n\nThree ember wardens guard the north gate. The gate warden Tilda Marsh hates them and wants them gone. She sells maps.\n\nOsric Vane (LE male human noble) took the seal himself. Nobody in town trusts Captain Brask, who was seen at the gate. Tilda Marsh works at the gate by day and wants a new lamp.")),
        part("glass", "The Glasshouse", 5, text("The map shows the house."), {"kind": "map", "title": "The Glasshouse", "page": 5}, text("**Random Encounters**"),
             text("| d6 | Who comes |\n|---|---|\n| 1-3 | 1d4 + 2 ember wardens |\n| 4-6 | one ogre |", "table")),
        part("g1", "1. Porch", 6, text("A 20-foot-square porch of iron and glass. A door in the east wall leads to area 2."), parent="glass"),
        part("g2", "2. Long Hall", 6, text("This hall is 20 feet wide and 60 feet long. 1d4 + 2 ember wardens attack anybody who comes in. A narrow stair to the north leads down to area 3, and a secret door in the south wall opens to area 4."), parent="glass"),
        part("g3", "3. Cellar", 7, text("Thick webs fill this room. An ogre sleeps here. A tunnel leads back to area 2."), parent="glass"),
        part("g4", "4. Vault", 7, text("Two wolves fight alongside the characters here, if nobody harmed them."), text("The seal lies on a stone table. Vane hides behind it. A pit trap opens before it (DC 13 Dexterity saving throw)."), parent="glass"),
    ],
    "monster.json": [
        {"id": "hag", "title": "Mire Hag Sister", "page": 9, "text": beast("Mire Hag Sister", "Medium fey, neutral evil", 13, 40, "2"), "record": None},
    ],
    "magic_item.json": [],
}

HEAD = """
const { linker, foesOn, tableFoes, countSaid, diceSaid } = await import(app + 'core/adventure.js');
const srd = (await read('compendium/monsters.json')).filter((m) => !m.legacy);
const link = linker([{ id: 'own-mire', name: 'Mire Hag Sister' }], srd);
const page = (text, kind = 'text') => ({ id: 'p', parts: [{ id: 'a', kind, text: link(text) }] });
"""


class ThePageAsAPicture(LiveServer):
    """What the DM draws a map again after. It is a page of the DM's own book."""

    def book(self, doc="glass", name="glass.pdf", where=None):
        from reportlab.pdfgen import canvas                    # noqa: PLC0415
        home = where or serve.SHELF / "adventures"
        home.mkdir(parents=True, exist_ok=True)
        c = canvas.Canvas(str(home / name), pagesize=(300, 400))
        c.drawString(40, 200, "An invented house")
        c.showPage()
        c.rect(40, 40, 200, 200, fill=1)
        c.showPage()
        c.save()
        serve.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        serve.MANIFEST.write_text(json.dumps({"processed": {"abc": {"file": name, "category": "adventures", "shelfPath": str(home / name), "outputDir": str(serve.EXTRACTED / doc)}}}), encoding="utf-8")

    @unittest.skipIf(missing(("pypdfium2", "PIL", "reportlab")), "the PDF packages are needed")
    def test_a_page_comes_as_a_picture(self):
        self.book()
        got = self.get("/api/shelf/page?book=glass&page=2", wait=40)
        self.assertEqual(got.status, 200)
        self.assertEqual(got.headers["Content-Type"], "image/jpeg")
        self.assertEqual(got.headers["Cache-Control"], "no-store")
        self.assertTrue(got.raw.startswith(b"\xff\xd8"))
        self.assertEqual(self.get("/api/shelf/page?book=glass&page=3", wait=40).status, 422)

    @unittest.skipIf(missing(("pypdfium2", "PIL", "reportlab")), "the PDF packages are needed")
    def test_a_page_that_asks_too_much_is_ended(self):
        import page_picture                                    # noqa: PLC0415
        import pdf_guard                                       # noqa: PLC0415
        self.book()
        with mock.patch.object(pdf_guard, "MEGABYTES", 1):
            got = self.get("/api/shelf/page?book=glass&page=1", wait=40)
        self.assertEqual((got.status, "memory" in got.body["error"]), (422, True))
        with mock.patch.object(page_picture, "PATIENCE", 0):
            self.assertEqual(self.get("/api/shelf/page?book=glass&page=1", wait=40).status, 422)
        self.assertEqual(self.get("/api/shelf/page?book=glass&page=1", wait=40).status, 200, "the next one is drawn")

    @unittest.skipIf(missing(("pypdfium2", "PIL", "reportlab")), "the PDF packages are needed")
    def test_only_a_book_of_the_library_and_only_for_the_dm(self):
        self.book()
        for bad in ("book=glass&page=x", "book=../glass&page=1", "book=&page=1", "book=glass&page=-1", "book=glass"):
            self.assertEqual(self.get(f"/api/shelf/page?{bad}").status, 400, bad)
        self.assertEqual(self.get("/api/shelf/page?book=other&page=1").status, 404)
        token = self.open_table()["token"]
        self.assertEqual(self.get("/api/shelf/page?book=glass&page=1").status, 401)
        player = table.join(table.read()["code"], "Pat")["token"]
        self.assertEqual(self.get("/api/shelf/page?book=glass&page=1", token=player).status, 403)
        self.assertEqual(self.get("/api/shelf/page?book=glass&page=1", token=token, wait=40).status, 200)
        # A file in the inbox that took the name of another is not that book.
        self.book(where=serve.INBOX)
        entry = json.loads(serve.MANIFEST.read_text(encoding="utf-8"))["processed"]["abc"]
        del entry["shelfPath"]
        for digest, want in (("abc", 404), (serve.file_hash(serve.INBOX / "glass.pdf"), 200)):
            serve.MANIFEST.write_text(json.dumps({"processed": {digest: entry}}), encoding="utf-8")
            self.assertEqual(self.get("/api/shelf/page?book=glass&page=1", token=token, wait=40).status, want)
        # A list that names a file somewhere else on the computer is not followed.
        self.book(doc="away", where=self.sandbox.dir / "elsewhere")
        self.assertEqual(self.get("/api/shelf/page?book=away&page=1", token=token).status, 404)


@unittest.skipUnless(NODE, "node is needed")
class WhoIsInIt(unittest.TestCase):
    HEAD = """
const { peopleFound, personLinker, asOne } = await import(app + 'core/people-found.js');
const book = (...texts) => texts.map((text, i) => ({ key: `s${i}`, title: `Part ${i}`, page: i + 1, text }));
const kinds = [{ id: 'priest', name: 'Priest' }, { id: 'bandit-captain', name: 'Bandit Captain' }, { id: 'bandit', name: 'Bandit' }];
"""

    def test_people_are_told_from_places_gods_and_words(self):
        got = ask(self.HEAD + """
const { people } = peopleFound(book(
  'The party comes to Harrowmere at dusk. In Harrowmere, the miller Jonna Pike offers a bed for the night. Pike wants her brother back. However, the road to Harrowmere is closed.',
  'A temple of Ummuth stands here. The priests of Ummuth chant. Ummuth, god of the tides, sleeps.',
  'A bandit captain named Roke leads the band. Roke hates the miller. He says so. When Roke falls, the Order of the Eel scatters. The Eel Blade lies here. Eel Blade hums.',
  'Sister Amaranth (LG female dwarf priest) waits in the crypt. However, nobody asks. Somebody saw Hodd.'), { kinds, not: ['Order of the Eel'] });
console.log(JSON.stringify(people.map((p) => [p.name, p.names, p.role, p.where[0], p.foe?.id || null, p.sure, p.want])));""")
        names = {p[0]: p for p in got}
        self.assertEqual(sorted(names), ["Amaranth", "Jonna Pike", "Roke"])
        self.assertEqual(names["Jonna Pike"][1:5], [["Jonna Pike", "Pike"], "miller", "s0", None])
        self.assertEqual(names["Jonna Pike"][6], "Pike wants her brother back.")
        self.assertEqual(names["Roke"][2:5], ["bandit captain", "s2", "bandit-captain"])
        self.assertEqual(names["Amaranth"][2:6], ["female dwarf priest", "s3", "priest", True])

    def test_one_person_under_two_names_is_asked(self):
        got = ask(self.HEAD + """
const { people } = peopleFound(book('The guide Wren Tully tells the party a tale. Wren Tully, also known as Greycap, hides her name. The smuggler Greycap sells salt. Greycap wants a boat.'));
const [a, b] = people; const one = asOne(a, b);
console.log(JSON.stringify([people.map((p) => [p.name, p.maybe]), one.names.sort(), one.maybe, one.n]));""")
        self.assertEqual(sorted(got[0]), [["Greycap", ["Wren Tully"]], ["Wren Tully", ["Greycap"]]])
        self.assertEqual(got[1:3], [["Greycap", "Wren Tully"], []])

    def test_names_become_links_once_in_a_paragraph(self):
        got = ask(self.HEAD + """
const link = personLinker([{ id: 'a', names: ['Jonna Pike', 'Pike'] }, { id: 'b', names: ['Amos Pike', 'Pike'] }]);
console.log(JSON.stringify([link('Jonna Pike and Jonna Pike. Pike waits, with Amos Pike.\\n\\n[Jonna Pike](people/x) sits. Spike-Amos Piker.'), personLinker([])('x')]));""")
        self.assertEqual(got[0], "[Jonna Pike](people/a) and Jonna Pike. Pike waits, with [Amos Pike](people/b).\n\n[Jonna Pike](people/x) sits. Spike-Amos Piker.")


@unittest.skipUnless(NODE, "node is needed")
class TheWorldOfIt(unittest.TestCase):
    """Regions, groups and quests, in invented books."""

    HEAD = """
const { regionsOfParts, worldOf } = await import(app + 'core/book-world.js');
const s = (title, text, depth = 0) => ({ key: title, title, text, depth, page: 1 });
"""

    def test_a_place_keeps_its_whole_name_where_the_rest_is_a_word(self):
        got = ask(self.HEAD + """
const names = (...all) => worldOf(all).regions.map((r) => r.name);
console.log(JSON.stringify([
  names(s('The City of Bells', 'The City of Bells lies on a lake.')),
  names(s('The Port of Lanterns', 'Many lanterns hang here.')),
  names(s('The Village of Harrowmere', 'Harrowmere is quiet.')),
  names(s('The Road', 'It leads to the city of Glass. In the city of Glass no glass breaks.')),
]));""")
        self.assertEqual(got, [["The City of Bells"], ["The Port of Lanterns"], ["Harrowmere"], ["City of Glass"]])

    def test_more_than_twelve_and_the_unsure_stand_apart(self):
        got = ask(self.HEAD + """
const many = Array.from({ length: 14 }, (_, i) => `The ${'ABCDEFGHIJKLMN'[i]}sh Guild sends its agents. The ${'ABCDEFGHIJKLMN'[i]}sh Guild asks for gold.`).join(' ');
const { factions } = worldOf([s('Talk', many + ' On the night of the Broken Watch nobody slept. The Broken Watch was long ago.')]);
console.log(JSON.stringify([factions.length, factions.filter((f) => f.on).length, factions.at(-1).name]));""")
        self.assertEqual(got, [15, 14, "Broken Watch"])

    def test_who_asks_the_party_for_something(self):
        got = ask(self.HEAD + """
const people = [{ name: 'Osric Vane', names: ['Osric Vane', 'Vane'] }, { name: 'Tilda Marsh', names: ['Tilda Marsh'] }];
const { quests } = worldOf([s('Talk', 'Osric Vane asks the characters to find the lost seal, which was stolen. He pays 200 gp. Tilda Marsh is here. She begs the party to free her brother from the mill. The guard tells the party to wait. Vane wants the characters to leave.')], [], 40, people);
console.log(JSON.stringify(quests.map((q) => [q.name, q.giver, q.reward, q.on, q.text])));""")
        self.assertEqual(got, [["Find the lost seal", "Osric Vane", "He pays 200 gp", True, "Osric Vane asks the characters to find the lost seal, which was stolen."],
                               ["Free her brother from the mill", "Tilda Marsh", "", False, "She begs the party to free her brother from the mill."]])

    def test_a_chapter_knows_its_region(self):
        got = ask(self.HEAD + """
const rows = [s('Chapter 1: Harrowmere', ''), s('The Inn', 'Saltby is far.', 1), s('Chapter 2: The Road', 'Saltby. To Saltby. In Saltby.'), s('The Gate', 'Saltby again. Harrowmere.', 1), s('Chapter 3', 'Saltby and Harrowmere.')];
console.log(JSON.stringify([...regionsOfParts(rows, [{ name: 'Harrowmere' }, { name: 'Saltby' }])]));""")
        self.assertEqual(got, [["Chapter 1: Harrowmere", "Harrowmere"], ["Chapter 2: The Road", "Saltby"]])


@unittest.skipUnless(NODE, "node is needed")
class APlace(unittest.TestCase):
    """The pages of a dungeon as one map."""

    PAGES = """
const P = (id, name, depth, order, text) => ({ id, name, depth, order, kind: 'place', within: 'r', adventure: 'a', parts: text ? [{ id: `${id}t`, text }] : [] });
const pages = [P('c', 'Chapter 1: The Lake', 1, 0, 'A cold lake.'), P('g', 'The Glasshouse', 2, 1, 'The house.'), P('g1', '1. Porch', 3, 2, 'A porch. A door in the east wall leads to area 2.'),
  P('g2', '2. Long Hall', 3, 3, 'A narrow stair to the north leads down to area 3, and a secret door in the south wall opens to area 4.'), P('g3', '3. Cellar', 3, 4, 'A tunnel leads back to area 2.'), P('g4', '4. Vault', 3, 5, 'A stone table.'),
  P('m', 'The Mill', 2, 6, '1. WHEEL HOUSE The great wheel turns.\\n\\n2. LOFT Sacks of flour. A hatch leads to area 1.')];
const { placesIn, placeOf, placeAbove, roomHead } = await import(app + 'core/place-map.js');
const { sceneMap, playersSee, dmSees } = await import(app + 'core/living-map.js');
"""

    def test_the_rooms_and_the_ways_come_from_the_pages(self):
        got = ask(self.PAGES + """
const map = sceneMap({ page: placeOf(pages[1], pages), heroes: [{ id: 'k', name: 'K' }] });
console.log(JSON.stringify({ places: placesIn(pages).map((p) => [p.page.id, p.rooms.map((r) => r.name)]), above: [placeAbove(pages[4], pages)?.head.id, placeAbove(pages[4], pages)?.n, placeAbove(pages[0], pages)],
  ways: map.ways.map((w) => [w.a, w.b, w.hidden]), at: Object.fromEntries(map.rooms.map((r) => [r.n, [r.x, r.y]])), pages: map.rooms.map((r) => r.page), names: dmSees(map).rooms.map((r) => r.label), sent: JSON.stringify(playersSee(map, { salt: 's' })) }));""")
        self.assertEqual(got["places"], [["g", ["Porch", "Long Hall", "Cellar", "Vault"]]])
        self.assertEqual(got["above"], ["g", 3, None])
        self.assertEqual(got["ways"], [["room:1", "room:2", False], ["room:2", "room:3", False], ["room:2", "room:4", True]])
        self.assertLess(got["at"]["3"][1], got["at"]["2"][1])
        self.assertGreater(got["at"]["4"][1], got["at"]["2"][1])
        self.assertGreater(got["at"]["2"][0], got["at"]["1"][0])
        self.assertEqual(got["pages"], ["g1", "g2", "g3", "g4"])
        self.assertEqual(got["names"][2], "3. Cellar")
        for word in ("Cellar", "Vault", "Long Hall", "g1", "secret", "1. "):
            self.assertNotIn(word, got["sent"], "the players get what they see and no number")

    def test_what_is_a_head_of_a_room(self):
        got = ask(self.PAGES + """
console.log(JSON.stringify(['3. Cellar', '3a. Cold Cellar', '3. CELLAR Webs fill it.', '3. Cellar. Webs fill it.', '3. Find the key', '3. The party walks on and meets somebody, who waves.', 'Cellar'].map((t) => { const h = roomHead(t); return h && [h.n, h.name]; })));""")
        self.assertEqual(got, [[3, "Cellar"], [301, "Cold Cellar"], [3, "Cellar"], [3, "Cellar"], None, None, None])

    def test_waterfall_ledge_and_fungus_are_drawn(self):
        got = ask("""
const { propsIn } = await import(app + 'core/living-map.js');
const { DRAWINGS } = await import(app + 'ui/map-drawings.js');
const said = ['A waterfall roars over a narrow ledge.', 'Two giant mushrooms glow.', 'Small mushrooms grow here.'].map((t) => propsIn(t).map((p) => p.draw));
console.log(JSON.stringify([said, ['waterfall', 'ledge', 'fungus'].map((d) => Boolean(DRAWINGS[d]))]));""")
        self.assertEqual(got, [[["waterfall", "ledge"], ["fungus"], ["mushrooms"]], [True, True, True]])

    def test_pressed_rooms_lie_as_in_the_book_and_keep_their_wall(self):
        got = ask(self.PAGES + """
const lay = { no: [], at: { 1: [0.1, 0.5], 2: [0.4, 0.5], 3: [0.4, 0.2] }, edge: { 2: [[0.3, 0.4], [0.5, 0.4], [0.5, 0.6], [0.4, 0.5], [0.3, 0.6]] }, scan: { tall: 1, feet: 200 } };
const map = sceneMap({ page: placeOf({ ...pages[1], run: { lay } }, pages) });
const seen = playersSee({ ...map, rooms: map.rooms.map((r) => ({ ...r, seen: true })) }, { salt: 's' });
const r = Object.fromEntries(map.rooms.map((x) => [x.n, x]));
console.log(JSON.stringify({ dx: r[2].x - r[1].x, dy: r[2].y - r[3].y, hall: [r[2].w, r[2].h, r[2].sized, r[2].poly.length], low: r[4].y > r[1].y + r[1].h, sent: seen.rooms[1].poly }));""")
        self.assertEqual((got["dx"], got["dy"]), (480, 480))
        self.assertEqual(got["hall"], [320, 320, True, 5])
        self.assertTrue(got["low"], "a room that was not pressed stands below the others")
        self.assertEqual(got["sent"][0], [-0.5, -0.5])


@unittest.skipUnless(NODE, "node is needed")
class TheWalls(unittest.TestCase):
    def test_a_room_is_followed_to_its_wall_and_not_through_the_door(self):
        got = ask("""
const { traced } = await import(app + 'core/trace.js');
const [w, h] = [1000, 800];
const grey = new Uint8Array(w * h).fill(60);
const floor = (x0, y0, x1, y1) => { for (let y = y0; y < y1; y += 1) for (let x = x0; x < x1; x += 1) grey[y * w + x] = 200 + ((x * 7 + y * 13) % 9); };
floor(100, 100, 400, 300); floor(600, 100, 900, 400); floor(400, 190, 600, 210);
for (let x = 100; x < 400; x += 30) for (let y = 100; y < 300; y += 1) grey[y * w + x] = 150;
for (let y = 190; y < 212; y += 1) for (let x = 249; x < 253; x += 1) grey[y * w + x] = 40;
const got = traced({ w, h, grey }, [{ n: 1, at: [0.25, 0.25] }, { n: 2, at: [0.75, 0.3] }]);
console.log(JSON.stringify([...got].map(([n, p]) => [n, Math.min(...p.map((q) => q[0])) * w, Math.max(...p.map((q) => q[0])) * w, Math.min(...p.map((q) => q[1])) * h, Math.max(...p.map((q) => q[1])) * h, p.length])));""")
        for row, want in zip(got, ((1, 100, 400, 100, 300), (2, 600, 900, 100, 400))):
            self.assertEqual(row[0], want[0])
            for a, b in zip(row[1:5], want[1:]):
                self.assertAlmostEqual(a, b, delta=14)
            self.assertLessEqual(row[5], 36)


@unittest.skipUnless(NODE, "node is needed")
class HowMany(unittest.TestCase):
    def test_the_number_of_the_dice_has_what_is_added_to_them(self):
        got = ask(HEAD + """
console.log(JSON.stringify([['1d4 + 2 '], ['1d4+2 '], ['2d4 '], ['1d6 \\u2212 1 '], ['three wary '], ['a dozen '], ['(2d6) ']].map(([w]) => [countSaid(w), diceSaid(w)])));""")
        self.assertEqual(got, [[5, "1d4+2"], [5, "1d4+2"], [5, "2d4"], [3, "1d6-1"], [3, None], [12, None], [7, "2d6"]])

    def test_the_dice_come_with_the_foes_of_a_scene(self):
        got = ask(HEAD + """
console.log(JSON.stringify(foesOn(page('Behind the door wait 1d4 + 2 ogres, and two wolves sleep.'))));""")
        self.assertEqual(got, [{"id": "ogre", "count": 5, "dice": "1d4+2"}, {"id": "wolf", "count": 2}])


@unittest.skipUnless(NODE, "node is needed")
class WhoIsHere(unittest.TestCase):
    def foes(self, *texts):
        return ask(HEAD + f"""
console.log(JSON.stringify({json.dumps(texts)}.map((t) => foesOn(page(t)).map((f) => [f.id, f.count, Boolean(f.named), Boolean(f.with)]))));""")

    def test_one_monster_of_the_rules_is_linked_after_a(self):
        got = self.foes("An ogre blocks the stair.", "The ogre snores.", "A single hungry troll waits.", "A troll guards the ford.",
                        "A guard nods at you. A cat purrs.", "A shadow falls over the yard.")
        self.assertEqual(got, [[["ogre", 1, False, False]], [], [], [["troll", 1, False, False]], [], []])

    def test_a_likeness_and_a_dead_one_are_nobody(self):
        got = self.foes("A statue of an ogre stands here.", "The idol is as tall as an ogre.", "An ogre lies dead in the ditch.", "An ogre lies in wait here.")
        self.assertEqual(got, [[], [], [], [["ogre", 1, False, False]]])

    def test_who_stands_with_the_party_is_no_foe(self):
        got = self.foes("Two ogres fight alongside the characters here.", "Three ogres are friendly to the party.",
                        "Two ogres attack unless they are friendly to the party.", "Two ogres and their allies hold the gate.",
                        "Two ogres fight alongside the party. Two ogres hold the gate.")
        self.assertEqual(got, [[["ogre", 1, True, True]], [["ogre", 1, True, True]], [["ogre", 2, False, False]], [["ogre", 2, False, False]],
                               [["ogre", 2, False, False]]])

    def test_what_a_table_brings_is_offered_row_by_row(self):
        got = ask(HEAD + """
const p = page('| d6 | Who comes |\\n|---|---|\\n| 1-2 | 1d4 + 2 ogres |\\n| 3-4 | two trolls and a Mire Hag Sister |\\n| 5-6 | nobody |', 'table');
console.log(JSON.stringify([foesOn(p), tableFoes(p)]));""")
        self.assertTrue(all(f["named"] for f in got[0]))
        self.assertEqual([(r["text"], [(f["id"], f["count"], f.get("dice")) for f in r["foes"]]) for r in got[1]],
                         [("1-2 \u00b7 1d4 + 2 ogres", [("ogre", 5, "1d4+2")]), ("3-4 \u00b7 two trolls and a Mire Hag Sister", [("troll", 2, None), ("own-mire", 1, None)])])


@unittest.skipUnless(NODE, "node is needed")
class TheParty(unittest.TestCase):
    def test_who_counts(self):
        got = ask("""
const { partyOf, partyNow } = await import(app + 'core/party.js');
const all = [{ id: 'a', campaignId: 'c1' }, { id: 'b', campaignId: 'c2' }, { id: 'c' }, { id: 'd', _error: 'x' }];
const ids = (x) => x.map((h) => h.id).join('');
const both = (camp, seats = []) => { const p = partyOf(all, camp, new Set(seats)); return [ids(p.party), ids(p.others)]; };
console.log(JSON.stringify([both({ id: 'c1' }), both({ id: 'c1', aside: ['c'] }), both({ id: 'c1' }, ['b']), both(null), ids(partyNow(all.slice(1, 2), { id: 'c1' }, new Set()))]));""")
        self.assertEqual(got, [["ac", "b"], ["a", "bc"], ["ab", "c"], ["abc", ""], "b"])



@unittest.skipUnless(NODE, "node is needed")
class WithoutABlock(unittest.TestCase):
    def test_who_is_found_and_who_is_not(self):
        got = ask(HEAD + """
const { lackingIn, standIns, oneOf } = await import(app + 'core/lacking.js');
const known = srd.map((m) => m.name);
const texts = ['Three ember wardens guard the gate.', 'Two grim ember wardens wait.', 'Two chairs and three barrels stand here.', 'Six wolves sleep.', 'A warden of the order is mentioned.',
  'Four **glimmerkin** hang from the roof.', 'Two hundred soldiers left years ago.', 'Two cave bears (use the polar bear statistics) attack.'].map((t, i) => ({ text: t, at: i }));
console.log(JSON.stringify({ got: lackingIn(texts, known).map((x) => [x.name, x.places, x.most]), near: standIns('Cave bear', srd, { line: texts[7].text })[0].name, one: ['wolves', 'watchmen', 'witches', 'harpies', 'goblins'].map(oneOf) }));""")
        self.assertEqual(sorted(got["got"]), [["Cave bear", 1, 2], ["Ember warden", 2, 3], ["Glimmerkin", 1, 4]])
        self.assertEqual((got["near"], got["one"]), ("Polar Bear", ["wolf", "watchman", "witch", "harpy", "goblin"]))

    def test_the_challenge_is_counted_from_the_numbers(self):
        got = ask(HEAD + """
const { blankFoe, foeFrom, measures } = await import(app + 'core/lacking.js');
const sizes = measures(srd); const ogre = srd.find((m) => m.id === 'ogre');
const make = (more) => foeFrom({ ...blankFoe('Ash Brute', ogre), ...more }, ogre, sizes, { id: 'c' });
const [same, big] = [make({}), make({ hp: 180, ac: 17, times: 3 })];
console.log(JSON.stringify({ same: [same.cr, same.name, same.madeFor, same.basedOn], big: big.cr, text: big.actions.map((a) => a.text) }));""")
        self.assertEqual(got["same"][1:], ["Ash Brute", "c", "ogre"])
        self.assertLessEqual(abs(got["same"][0] - 2), 1)
        self.assertGreater(got["big"], 5)
        self.assertEqual(got["text"][0], "The ash brute makes three attacks.")


@unittest.skipUnless(NODE, "node is needed")
class AnswersKept(unittest.TestCase):
    """What is laid on a book again, and what is there already: the cases a second pair of eyes found."""
    HEAD = """
const A = await import(app + 'core/book-answers.js'), V = await import(app + 'core/adventure.js');
const text = (w, n = 30) => Array.from({ length: n }, (_, i) => w + i).join(' ');
const row = (key, title, words, more = {}) => ({ key, title, depth: 0, page: 1, front: false, foes: [], on: true, holds: [key], blocks: words ? [{ kind: 'text', title: '', text: words }] : [], ...more });
const review = (rows, more = {}) => ({ title: 'B', rows, monsters: [], items: [], people: [], world: { factions: [], regions: [], quests: [] }, ...more });
const who = (key, on) => ({ key, name: key, names: [key], role: '', where: [], want: '', said: [], foe: null, n: 1, score: 1, sure: on, on, maybe: [] });
const page = (id, name, words, holds, more = {}) => ({ id, name, holds, parts: words ? [{ id: 'x', text: words, who: 'dm' }] : [], ...more });
const held = (...pages) => ({ pages, keys: new Set(pages.flatMap((p) => p.holds || [])) });
const again = (make, turn) => { const r = make(); const f = A.asFound(r); turn(r); return { said: A.answersIn(r, f), r }; };
"""

    def ask(self, script):
        return ask(self.HEAD + script)

    def test_a_part_is_there_only_when_its_own_words_are(self):
        got = self.ask("""
const w = text('bell');
const quest = V.settle([row('h', 'Hall', w)], held(page('q', 'Quest', w, [], { kind: 'quest' })));
const twin = V.settle([row('a', '4. Guard Post', w), row('b', '9. Guard Post', w)], held(page('p', '4. Guard Post', w, ['a'])));
const two = text('reed'), cut = V.settle([row('a', 'One', w), row('b', 'Two', two)], held(page('p', 'One', `${w}\n\n${two}`, ['a'])));
const joined = V.settle([row('n', 'Both', `${w}\n\n${two}\n\n${text('ash')}`)], held(page('p', 'One', w, ['x']), page('o', 'Two', two, ['y']), page('r', 'Three', text('ash'), ['z'])));
console.log(JSON.stringify([quest, twin, cut, joined].map((h) => [...h.inside.keys()])));""")
        self.assertEqual(got, [[], [], ["b"], ["n"]])

    def test_a_lay_goes_to_one_place(self):
        got = self.ask("""
const rows = [row('a', 'Ground Floor', text('a')), row('b', 'Ground Floor', text('b'))];
const kept = { lays: [{ key: 'a', title: 'Ground Floor', lay: { at: 1 } }] };
const fresh = [row('new', 'Ground Floor', 'x')];
console.log(JSON.stringify([rows.map((r) => A.layFor(kept, r, rows)), A.layFor(kept, fresh[0], fresh)]));""")
        self.assertEqual(got, [[{"at": 1}, None], {"at": 1}])

    def test_unticked_after_two_were_one_stays_unticked(self):
        got = self.ask("""
const { asOne } = await import(app + 'core/people-found.js');
const make = () => review([], { people: [who('Osric Vane', false), who('Osric', true)] });
const { said } = again(make, (r) => { const one = asOne(r.people[0], r.people[1]); one.on = false; r.people = [one]; });
const fresh = make(); A.layAnswers(fresh, { answers: said });
console.log(JSON.stringify(fresh.people.map((p) => [p.key, p.on])));""")
        self.assertEqual(got, [["Osric Vane", False]])

    def test_a_corrected_title_is_known_under_another_key(self):
        got = self.ask("""
const { correctReview } = await import(app + 'core/spellings.js');
const fixes = [{ from: 'Thomwick', to: 'Thornwick' }];
const { said } = again(() => review([row('a', 'Thomwick Hall', text('Thomwick'))]), (r) => { correctReview(r, fixes); r.rows[0].on = false; });
const fresh = review([row('other', 'Thomwick Hall', text('Thomwick'))]);
const { lost } = A.layAnswers(fresh, { answers: said, spellings: fixes });
console.log(JSON.stringify([fresh.rows.map((r) => [r.title, r.on]), lost.length]));""")
        self.assertEqual(got, [[["Thornwick Hall", False]], 0])

    def test_joined_parts_keep_their_frame_and_their_place(self):
        got = self.ask("""
const { frameIt } = await import(app + 'core/read-aloud.js');
const words = 'You see a lamp that burns green, and your breath hangs white before you.';
const make = (...more) => review([row('a', 'The Long', ''), row('b', 'Hall', words), row('c', 'Well', text('c')), ...more]);
const { said } = again(() => make(), (r) => { r.rows = V.joined(r.rows, 1); frameIt(r.rows[0]); });
const same = make(); A.layAnswers(same, { answers: said });
const grown = make(row('d', 'New', text('d'))); const g = A.layAnswers(grown, { answers: said });
const gone = review([row('a', 'The Long', text('a')), row('c', 'Well', text('c'))]); A.layAnswers(gone, { answers: said });
console.log(JSON.stringify([same, grown, gone].map((r) => r.rows.map((x) => [x.title, x.blocks[0]?.kind])).concat([g.lost.map((a) => a.k)])));""")
        self.assertEqual(got, [[["The Long Hall", "read"], ["Well", "text"]], [["The Long Hall", "read"], ["Well", "text"], ["New", "text"]], [["The Long", "text"], ["Well", "text"]], ["order"]])

    def test_two_pages_of_the_app_lose_nothing_of_each_other(self):
        got = self.ask("""
const a = (key, v) => ({ k: 'person', key, f: 'on', v });
const out = A.withChanges({ answers: [a('x', true), a('y', true), a('z', false)] }, { answers: [a('x', true), a('y', true)] }, { answers: [a('x', false)] });
console.log(JSON.stringify(out.answers.map((q) => [q.key, q.v])));""")
        self.assertEqual(got, [["x", False], ["z", False]])


class AtTheDesk(adventure.Mill):
    def hero(self, hid, **more):
        """One like Kim, of another name."""
        rec = {**json.loads((self.sandbox.data / "characters" / "kim.json").read_text(encoding="utf-8")), "id": hid, "name": hid.title(), **more}
        (self.sandbox.data / "characters" / f"{hid}.json").write_text(json.dumps(rec), encoding="utf-8")

    def tabs(self, page, label):
        return [t.split(" ")[0] for t in page.locator(f".hero-tabs[aria-label='{label}'] button").all_inner_texts()]

    def test_others_do_not_count_and_one_is_removed(self):
        self.hero("zed", campaignId="somewhere-else")
        page = self.desk()
        page.click("#modes [data-place='party']")
        page.locator(".hero-tabs").first.wait_for()
        self.assertNotIn("Zed", self.tabs(page, "Whose page"))
        self.assertEqual(self.tabs(page, "Others on this computer"), ["Zed"])
        page.click("[data-keep='hero:tab:zed']")
        page.click("[data-keep='hero:aside:zed']")
        self.until(page, "() => document.querySelector(\".hero-tabs[aria-label='Whose page']\")?.innerText.includes('Zed')")
        self.assertNotEqual(self.one_hero("zed")["campaignId"], "somewhere-else")
        page.click("[data-keep='hero:aside:zed']")
        self.until(page, "() => document.querySelector(\".hero-tabs[aria-label='Others on this computer']\")?.innerText.includes('Zed')")
        page.click("[data-keep='hero:remove:zed']")
        page.get_by_role("button", name="Cancel").click()
        self.assertTrue((self.sandbox.data / "characters" / "zed.json").exists())
        page.click("[data-keep='hero:remove:zed']")
        page.get_by_role("button", name="Remove without a file").click()
        self.until(page, "() => !document.querySelector(\"[data-keep='hero:tab:zed']\")")
        self.assertFalse((self.sandbox.data / "characters" / "zed.json").exists())
        self.assertEqual(page.crashed, [])

    def glass(self):
        self.shelve(GLASS)
        return self.brought()

    def scan(self):
        """An invented map as a book has it: dark stone, light floors, the numbers part of the picture."""
        from PIL import Image, ImageDraw                       # noqa: PLC0415
        im = Image.new("RGB", (1000, 1200), (70, 64, 60))
        d = ImageDraw.Draw(im)
        for box_ in ((100, 560, 300, 720), (420, 540, 760, 700), (480, 160, 720, 360), (500, 900, 700, 1080)):
            d.rectangle(box_, fill=(214, 200, 176), outline=(20, 18, 16), width=6)
        d.rectangle((300, 620, 420, 650), fill=(214, 200, 176))
        d.rectangle((590, 360, 620, 540), fill=(214, 200, 176))
        out = io.BytesIO()
        im.save(out, "PNG")
        return out.getvalue()

    def test_the_map_of_a_whole_place_is_drawn_again_after_the_book(self):
        page = self.glass()
        asked = []
        page.route("**/api/shelf/page?*", lambda r: (asked.append(r.request.url), r.fulfill(body=self.scan(), content_type="image/png")))
        page.set_viewport_size({"width": 1366, "height": 680})
        page.evaluate("() => { location.hash = '#dm-screen/out'; }")
        page.locator("[data-keep='maproom:world']").first.click()
        page.locator(".map-room").wait_for()
        which = page.locator("[data-keep='mr:which']")
        self.assertIn("The Glasshouse (4 rooms)", which.inner_text())
        which.select_option(label="The Glasshouse (4 rooms)")
        # Every room is there from the words alone, with its number for the DM.
        self.until(page, "() => ['1. Porch', '2. Long Hall', '3. Cellar', '4. Vault'].every((w) => document.querySelector('.lm-over').textContent.includes(w))")
        page.get_by_role("tab", name="What is here").click()
        page.click("[data-keep='mr:room:room:3']")
        page.click("[data-keep='mr:enter:room:3']")
        self.until(page, "() => document.querySelector('[data-room=\"room:3\"] [aria-pressed]').textContent === 'Seen'")
        page.click("[data-keep='mr:stop']")
        page.get_by_role("tab", name="Sizes and places").click()
        page.click("[data-keep='mr:lay:again']")
        page.locator(".sg-pic image").wait_for(state="attached")
        self.assertRegex(asked[0], r"book=drowned-mill&page=5$")
        for x, y in ((0.2, 0.53), (0.58, 0.52), (0.6, 0.22), (0.6, 0.83)):
            at = page.locator(".sg-pic").bounding_box()
            stage = page.locator(".sg-stage").bounding_box()
            page.evaluate("([y]) => { const s = document.querySelector('.sg-stage'); s.scrollTop = y * document.querySelector('.sg-pic').getBoundingClientRect().height - s.clientHeight / 2; }", [y])
            at = page.locator(".sg-pic").bounding_box()
            self.assertLess(stage["y"], at["y"] + y * at["height"])
            page.mouse.click(at["x"] + x * at["width"], at["y"] + y * at["height"])
        self.until(page, "() => document.querySelectorAll('.sg-wall').length === 4")
        self.assertIn("All 4 are placed.", page.inner_text(".sg-say"))
        page.fill("[data-keep='sg:feet']", "150")
        page.click("[data-keep='sg:draw']")
        self.until(page, "() => !document.querySelector('.is-guide') && document.querySelector('.lm-stage')")
        head = next(p for p in self.all("pages") if p["name"] == "The Glasshouse")
        lay = head["run"]["lay"]
        self.assertEqual(sorted(lay["at"]), ["1", "2", "3", "4"])
        self.assertEqual(lay["scan"], {"page": 5, "tall": 1.2, "feet": 150})
        xs, ys = zip(*lay["edge"]["2"])
        for got, want in zip((min(xs), max(xs), min(ys), max(ys)), (0.42, 0.76, 0.45, 0.583)):
            self.assertAlmostEqual(got, want, delta=0.025)
        self.assertNotIn("data:image", json.dumps(head))
        # The scene of a room has that wall and its feet too, and so has a fight there.
        which.select_option(label=[o for o in which.inner_text().split("\n") if "2. Long Hall" in o][0])
        page.get_by_role("tab", name="Sizes and places").click()
        self.assertEqual(page.locator("[data-keep='mr:lay:again']").count(), 0)
        ratio = page.evaluate("() => { const b = document.querySelector('.lm-feet')?.getBBox(); return b && b.width / b.height; }")
        self.assertIsNone(ratio, "no squares before the DM wants them")
        page.get_by_role("tab", name="The look").click()
        page.click("[data-keep='mr:squares']")
        page.locator(".lm-feet").first.wait_for(state="attached")
        b = page.evaluate("() => { const b = document.querySelector('.lm-feet').getBBox(); return [b.width, b.height]; }")
        self.assertAlmostEqual(b[0], 50 * 8, delta=41)
        self.assertAlmostEqual(b[1], 25 * 8, delta=41)
        self.assertEqual(page.crashed, [])

    def test_the_people_of_the_book(self):
        self.shelve(GLASS)
        page = self.review()
        who = lambda name: page.locator(f"[data-person='{name}']")
        self.assertIn("male human noble, in 4. Vault, stat block: Noble", who("Osric Vane").inner_text())
        self.assertIn("Page 3", who("Osric Vane").inner_text())
        self.assertTrue(who("Tilda Marsh").locator("input").is_checked())
        page.click("[data-keep='adv-unsure'] summary")
        self.assertFalse(who("Brask").locator("input").is_checked())
        self.bring(page)
        got = {p["name"]: p for p in self.all("npcs") if p.get("adventure")}
        self.assertEqual(sorted(got), ["Osric Vane", "Tilda Marsh"])
        osric = got["Osric Vane"]
        self.assertIs(osric["shown"], False)
        self.assertNotIn("want", osric)
        self.assertNotIn("where", osric, "both go to the players when he is shown")
        self.assertTrue(any("Stat block: [Noble](monsters/noble)" in x for x in osric["notes"]))
        bells = next(r for r in self.all("campaigns")[0]["regions"] if r["name"] == "The City of Bells")
        chapter = self.one("Chapter 1: The City of Bells")
        self.assertEqual((chapter["regionId"], bells["terrain"]), (bells["id"], "urban"))
        quest = self.one("Find the lost seal")
        self.assertEqual((quest["giverId"], quest["regionId"], quest["state"], quest["shown"]), (osric["id"], bells["id"], "rumour", False))
        vault = json.dumps(self.one("4. Vault")["parts"])
        self.assertIn(f"[Vane](people/{osric['id']}) hides", vault)
        self.assertIn(f"[Tilda Marsh](people/{got['Tilda Marsh']['id']})", json.dumps(self.one("Chapter 1: The City of Bells")["parts"]))
        self.assertEqual(page.crashed, [])

    def test_what_the_dm_put_in_by_hand_is_left_alone(self):
        page = self.glass()
        camp = self.all("campaigns")[0]
        put = lambda kind, rec: (self.sandbox.data / kind / f"{rec['id']}.json").write_text(json.dumps(rec), encoding="utf-8")
        cellar = self.one("3. Cellar")
        cellar["parts"][0]["text"] = "My own words. An ogre sleeps here."
        cellar["run"] = {"lay": {"v": 1, "no": [], "rooms": {"1": [6, 6]}}}
        put("pages", cellar)
        tilda = next(p for p in self.all("npcs") if p["name"] == "Tilda Marsh")
        (self.sandbox.data / "npcs" / f"{tilda['id']}.json").unlink()
        put("npcs", {"id": "npc-mine", "name": "Tilda Marsh", "notes": ["Mine."], "shown": True, "campaignId": camp["id"]})
        put("custom-monsters", {"id": "own-warden", "name": "Ember Warden", "custom": True, "hp": 20, "ac": 14})
        before = {k: {r["id"]: r for r in self.all(k)} for k in ("pages", "npcs", "custom-monsters", "maps")}
        page.goto(f"{self.base}/?again=1#dm-deck")
        self.assertEqual(page.evaluate("document.readyState") and page.crashed, [])
        page = self.review()
        self.assertIn("You have one of this name", page.locator("[data-person='Tilda Marsh']").inner_text())
        self.bring(page)
        after = {k: {r["id"]: r for r in self.all(k)} for k in before}
        for kind, rows in before.items():
            self.assertEqual(after[kind], rows, kind)
        self.assertEqual(page.crashed, [])

    def test_the_answers_stay_with_the_book(self):
        self.shelve(GLASS)
        page = self.review()
        page.locator("[data-person='Tilda Marsh'] input").uncheck()
        page.click("[data-keep='adv-unsure'] summary")
        page.locator("[data-person='Brask'] input").check()
        page.locator("[data-row] input").nth(2).uncheck()
        row = page.locator("[data-row]", has_text="Chapter 1")
        row.get_by_role("button", name="Look at").click()
        page.get_by_label("Name", exact=True).fill("The Town")
        page.locator(".adv").get_by_role("button", name="Leave it").first.click()
        self.came(lambda: sorted((a["k"], a["f"], a["v"]) for a in self.all("realms")[0]["answers"] if a["k"] != "row"), [("person", "on", False), ("person", "on", True)])
        # The book is read again by a better reader: a heading is another one, a monster is gone, a room is new.
        later = json.loads(json.dumps(GLASS))
        rows = later["sections.json"]
        rows[1].update(id="first", title="1: City")
        rows.pop(2)
        self.shelve(later)
        page = self.review()
        self.assertIn("The Town", page.locator("[data-row='first']").inner_text())
        self.assertFalse(page.locator("[data-person='Tilda Marsh'] input").is_checked())
        page.click("[data-keep='adv-unsure'] summary")
        self.assertTrue(page.locator("[data-person='Brask'] input").is_checked())
        self.assertIn("answers you gave about this book before", page.locator("[data-answers]").inner_text())
        page.click("[data-keep='adv-lost'] summary")
        self.assertIn("The part The Glasshouse: not ticked", page.locator("[data-keep='adv-lost']").inner_text())
        page.click("[data-keep='adv-forget']")
        page.locator("[data-answers]").wait_for(state="detached")
        page.locator("[data-person='Tilda Marsh']").wait_for()
        self.assertTrue(page.locator("[data-person='Tilda Marsh'] input").is_checked())
        self.assertEqual(page.crashed, [])

    def test_how_this_adventure_stands(self):
        page = self.glass()
        page.click("[data-keep^='adv-stands:'] summary")
        line = lambda what: page.locator(f".adv-stands [data-row='{what}']").inner_text().replace("\n", " ")
        page.locator(".adv-stands").wait_for()
        self.assertIn("1 whole place", line("Maps"))
        self.assertIn("2 people, 0 shown", line("People"))
        self.assertIn("1 without a stat block", line("Creatures"))
        page.click("[data-keep='stands:lacks']")
        page.locator("[data-lacks] .lacking, [data-lacks] li").first.wait_for()
        self.assertEqual(page.crashed, [])

    def test_words_to_the_players_get_their_frame_and_dice_their_number(self):
        book = json.loads(json.dumps(GLASS))
        rows = book["sections.json"]
        rows[-1]["parts"] = [{"kind": "text", "text": "You see a lamp that burns green, and your breath hangs white before you.\n\nThe lamp deals ld4 cold damage, and ldlO to whoever lifts it."}]
        rows.append({**rows[-1], "id": "bare", "title": "Errata", "parts": [], "text": ""})
        self.shelve(book)
        page = self.review()
        self.assertFalse(page.locator("[data-row='bare'] input").is_checked())
        self.assertEqual(page.locator("[data-aloud]").get_attribute("data-aloud"), "1")
        page.locator(".names-check .btnrow button", has_text="Correct the").click()
        page.click("[data-keep='adv-aloud']")
        self.assertEqual(page.locator("[data-aloud]").count(), 0)
        self.bring(page)
        last = self.one(rows[-2]["title"])
        self.assertEqual([p.get("as") for p in last["parts"]], ["read", None])
        self.assertIn("1d4 cold damage, and 1d10", last["parts"][1]["text"])
        self.assertNotIn("Errata", [p["name"] for p in self.all("pages")])
        self.assertEqual(page.crashed, [])

    def test_a_better_reading_brings_nothing_in_twice(self):
        page = self.glass()
        before = {p["id"]: p for p in self.all("pages")}
        book = json.loads(json.dumps(GLASS))
        rows = book["sections.json"]
        at = next(i for i, s in enumerate(rows) if s["title"] == "3. Cellar")
        # What was one page is three now, under other keys, and one of them was never read before.
        text = next(p["text"] for p in rows[at]["parts"] if p["kind"] == "text")
        rows[at:at + 1] = [{**rows[at], "id": "below", "title": "Below", "parts": []},
                           {**rows[at], "id": "below/cellar", "parent": "below", "title": "The Cellar", "parts": [{"kind": "text", "text": text}]},
                           {**rows[at], "id": "below/well", "parent": "below", "title": "The Well", "parts": [{"kind": "text", "text": "A rope hangs into black water, and something pulls at it from below."}]}]
        self.shelve(book)
        page.goto(f"{self.base}/?again=1#dm-deck")
        page = self.review()
        self.assertIn("on 3. Cellar", page.locator("[data-row='below/cellar']").inner_text())
        self.assertNotIn("already", page.locator("[data-row='below/well']").inner_text())
        self.assertIn("smaller parts", page.locator("[data-inside]").inner_text())
        self.bring(page)
        after = {p["id"]: p for p in self.all("pages")}
        self.assertEqual({k: after[k] for k in before}, before)
        self.assertEqual(sorted(p["name"] for k, p in after.items() if k not in before), ["Below", "The Well"])
        self.assertEqual(page.crashed, [])

    def test_the_lands_lie_as_on_the_map_and_the_roads_have_miles(self):
        page = self.glass()
        camp = self.all("campaigns")[0]
        camp["regions"] = [{"id": "east", "name": "Eastmark", "terrain": "forest"}, {"id": "west", "name": "Westmark", "terrain": "hills"}]
        (self.sandbox.data / "campaigns" / f"{camp['id']}.json").write_text(json.dumps(camp), encoding="utf-8")
        page.route("**/api/shelf/page?*", lambda r: r.fulfill(body=self.scan(), content_type="image/png"))
        page.goto(f"{self.base}/?again=1#dm-screen/out")
        page.locator("[data-keep='maproom:world']").first.click()
        page.get_by_role("tab", name="What is here").click()
        page.click("[data-keep='mr:lands']")
        page.locator(".sg-pic image").wait_for(state="attached")
        names = page.locator(".sg-side .mr-name").all_inner_texts()
        at = page.locator(".sg-pic").bounding_box()
        for name in names:
            page.mouse.click(at["x"] + (0.8 if name == "Eastmark" else 0.2) * at["width"], at["y"] + 0.3 * at["height"])
        page.fill("[data-keep='sg:feet']", "500")
        page.click("[data-keep='sg:draw']")
        self.until(page, "() => document.querySelector('.lm-miles')?.textContent === '300 miles'")
        living = self.all("campaigns")[0]["screen"]["living"]
        self.assertGreater(living["at"]["east"][0], living["at"]["west"][0])
        page.click("[data-keep='mr:theirs']")
        self.assertEqual(page.locator(".mr-stage .lm-miles").count(), 0, "how far it is stays with the DM")
        self.assertEqual(page.crashed, [])

    def test_a_creature_without_a_stat_block_gets_one(self):
        self.shelve(GLASS)
        page = self.review()
        row = page.locator("[data-lacking='ember warden']")
        self.assertIn("up to 5", row.inner_text())
        self.assertEqual(page.locator("[data-lacking]").count(), 1)
        row.get_by_role("button", name="Make a stat block: Ember warden").click()
        self.assertIn("challenge", page.inner_text(".foe-form"))
        page.fill("[data-foe='hp']", "52")
        page.fill("[data-foe='ac']", "15")
        page.click("[data-foe='keep']")
        page.locator("[data-stands='ember warden']").wait_for()
        made = next(m for m in self.all("custom-monsters") if m["name"] == "Ember warden")
        self.assertEqual([made["hp"], made["ac"], made["dmOnly"]], [52, 15, True])
        self.assertGreater(made["cr"], 0.25)
        self.bring(page)
        self.assertIn(f"[ember wardens](monsters/{made['id']})", self.one("2. Long Hall")["parts"][0]["text"])
        self.assertEqual(page.crashed, [])

    def test_it_is_said_once_for_what_came_in_already_and_can_be_undone(self):
        page = self.glass()
        was = {p["id"]: p for p in self.all("pages")}
        page.click("[data-keep^='adv-lacks:'] summary")
        row = page.locator("[data-lacking='ember warden']")
        row.get_by_role("button", name="Ember warden: use Guard", exact=True).click()
        page.locator("[data-stands='ember warden']").wait_for()
        hall = self.one("2. Long Hall")["parts"][0]["text"]
        self.assertIn("[ember wardens](monsters/guard)", hall)
        self.assertEqual(hall.replace("[ember wardens](monsters/guard)", "ember wardens"), was[self.one("2. Long Hall")["id"]]["parts"][0]["text"])
        page.click("[data-keep='lack:undo']")
        row.wait_for()
        for p in self.all("pages"):
            self.assertEqual([x["text"] for x in p["parts"]], [x["text"] for x in was[p["id"]]["parts"]], p["name"])
        self.assertEqual(page.crashed, [])

    def one_hero(self, hid):
        return json.loads((self.sandbox.data / "characters" / f"{hid}.json").read_text(encoding="utf-8"))

    def test_the_lobby_lets_go_of_one_that_nobody_plays(self):
        self.hero("zed")
        opened = self.open_table()
        ann = self.join(opened["code"], "Ann")["token"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": "kim"}, token=ann).status, 200)
        page = self.desk("lobby", token=opened["token"])
        page.click(".lobby-heroes summary")
        self.assertEqual(page.locator("[data-keep='hero:remove:kim']").count(), 0)
        self.assertIn("Ann plays", page.inner_text(".lobby-heroes"))
        page.click("[data-keep='hero:remove:zed']")
        page.get_by_role("button", name="Remove without a file").click()
        self.until(page, "() => !document.querySelector(\"[data-keep='hero:remove:zed']\")")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
