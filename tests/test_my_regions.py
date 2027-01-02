"""A history of the DM's own regions: what is worked out of the campaign for it,
what the DM puts right, and the panel. The server's side, tools/world_bridge.py,
has tests of its own: here answer() stands in its place, in the form the two
have agreed on.
"""
from __future__ import annotations

import copy
import json
import shutil
import unittest

import tests.test_words as words
from tests.test_free_things import as_map, b64, DROP, parts
from tests.test_history_tool import node
from tests.test_words import CAMPAIGN, Screens
import world_bridge
import world_history

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

region = lambda i, name=None, **more: {"id": i, "name": name or i.upper(), "terrain": "forest", "priceMod": 1, **more}
faction = lambda i, name=None, **more: {"id": i, "name": name or i.upper(), "public": True, **more}
pin = lambda i, x, y: {"id": i, "x": x, "y": y}


def camp(*regions, factions=(), **more):
    return {**CAMPAIGN, "regions": list(regions), "factions": list(factions), **more}


def made(**states):
    """What a file left on the campaign: s1={"id": "a", "near": ["s2"], ...}."""
    return {"fromWorlds": {"azgaar-1": {"name": "Veld", "w": 800, "h": 400, "made": states}}}


@unittest.skipUnless(shutil.which("node"), "node is not here")
class TheLand(unittest.TestCase):
    maxDiff = None

    def land(self, campaign, **given):
        return node("const l = await import(app + '/core/world-land.js'); return l.landOf(g.c, g.given);", c=campaign, given=given)

    def pairs(self, got):
        return [a + b for a, b, _how in got["land"]["touch"]]

    def joined(self, got):
        ids = [p["id"] for p in got["land"]["places"]]
        seen, todo = {ids[0]}, [ids[0]]
        while todo:
            at = todo.pop()
            for a, b, _how in got["land"]["touch"]:
                if at in (a, b) and (other := b if at == a else a) not in seen:
                    seen.add(other)
                    todo.append(other)
        return seen == set(ids)

    def test_it_is_in_the_form_the_server_asks_for(self):
        got = self.land(camp(region("b", "District 9", heldBy="f1", terrain="coast"), region("a", "  Salt\nMarch "), region("c", heldBy="gone"),
                             factions=[faction("f1", "House: North"), faction("f2")]))
        self.assertEqual(got["land"]["places"], [
            {"id": "a", "name": "Salt March", "power": None, "size": "middling", "terrain": "forest", "coast": False},
            {"id": "b", "name": "District 9", "power": "f1", "size": "middling", "terrain": "coast", "coast": True},
            {"id": "c", "name": "C", "power": None, "size": "middling", "terrain": "forest", "coast": False}])
        self.assertEqual(got["land"]["powers"], [{"id": "f1", "name": "House: North"}], "only who holds something")
        self.assertTrue(all(a < b and how == "land" for a, b, how in got["land"]["touch"]))

    def test_the_page_and_the_server_agree_on_the_limits(self):
        most, sizes, land = node("""const l = await import(app + '/core/world-land.js'); return [l.MOST_PLACES, l.SIZES, l.landOf(g.c).land];""",
                                 c=camp(*(region(f"r{i}", "N" * 300, terrain="planar") for i in range(60)), factions=[faction("f", "F" * 300)]))
        self.assertEqual((most, sizes), (world_bridge.MOST_PLACES, list(world_bridge.SIZES)))
        self.assertEqual(world_bridge.checked(land)["places"], land["places"], "it takes what the page sends, as it is")

    def test_strange_records_do_not_stop_it(self):
        for c in (None, {}, {"regions": None, "factions": 7}, {"regions": [None, 7, {"name": "x"}, {"id": 3}]}):
            self.assertEqual(self.land(c)["land"], {"places": [], "powers": [], "touch": []})
        got = self.land(camp(region("a", ""), region("a", "Twice"), region("b", "x" * 900, terrain=None), fromWorlds={"w": {"made": {"s1": None, "s2": {"id": "b", "near": "all"}}}},
                             worldHistory={"land": {"places": [1], "touch": {"a|b": "yes"}}}))
        self.assertEqual([len(p["name"]) for p in got["land"]["places"]], [5, 200])
        self.assertEqual(self.pairs(got), ["ab"])

    def test_neighbours_by_the_pins_are_those_with_nobody_between(self):
        c = camp(*(region(i) for i in "abcd"))
        row = self.land(c, pins=[pin(i, n / 10, .5) for n, i in enumerate("abcd")])
        self.assertEqual(self.pairs(row), ["ab", "bc", "cd"])
        self.assertEqual(row["guesses"]["b"], {"size": "guess", "coast": "guess", "touch": {"a": "pins", "c": "pins"}})
        square = self.land(c, pins=[pin("a", 0, 0), pin("b", 1, 0), pin("c", 0, 1.1), pin("d", 5, 5)])
        self.assertIn("ab", self.pairs(square))
        self.assertTrue(self.joined(square))
        # A region without a pin stands where its places do.
        by_towns = self.land(c, pins=[pin("a", 0, 0), pin("c", .2, 0), pin("d", .9, 0)], towns=[pin("b", .05, .01), pin("b", .15, -.01)])
        self.assertEqual(self.pairs(by_towns), ["ab", "bc", "cd"])

    def test_a_wide_map_is_not_read_as_a_square_one(self):
        c = camp(region("a"), region("b"), region("t"))
        sheet = {"w": 2000, "h": 500, "pins": [{"id": "1", "linkKind": "region", "linkId": "a", "x": .4, "y": .5}, {"id": "2", "linkKind": "region", "linkId": "b", "x": .6, "y": .5},
                                              {"id": "3", "linkKind": "page", "linkId": "pg", "regionId": "t", "x": .5, "y": .8}, None, {"id": "4", "linkKind": "region", "linkId": "gone", "x": 0, "y": 0}]}
        got = node("const l = await import(app + '/core/world-land.js'); return [l.onMap(g.sheet, g.c), l.onMap(null, g.c), l.landOf(g.c, l.onMap(g.sheet, g.c)).land.touch, l.landOf(g.c, l.onMap({ ...g.sheet, w: 500 }, g.c)).land.touch];", c=c, sheet=sheet)
        self.assertEqual([p["id"] for p in got[0]["pins"] + got[0]["towns"]], ["a", "b", "t"])
        self.assertEqual(got[1], {"pins": [], "towns": []})
        self.assertEqual(got[2], [["a", "t", "land"], ["b", "t", "land"]], "four times as wide, t does lie between")
        self.assertEqual(got[3], [["a", "b", "land"], ["a", "t", "land"], ["b", "t", "land"]])

    def test_without_any_place_it_stays_as_it_was(self):
        c = camp(*(region(f"reg-{i}") for i in range(12)))
        one = self.land(c)
        self.assertTrue(self.joined(one))
        self.assertEqual({v for g in one["guesses"].values() for v in g["touch"].values()}, {"guess"})
        later = copy.deepcopy(c)
        later.update(day=900, name="Other")
        later["regions"].reverse()
        for r in later["regions"]:
            r.update(name="New " + r["name"], note="x")
        two = self.land(later)
        self.assertEqual(two["land"]["touch"], one["land"]["touch"])
        self.assertTrue(node("const l = await import(app + '/core/world-land.js'); return l.sameLand(g.a, g.b);", a=one["land"], b=two["land"]), "a new name is no change")
        # And with a map that shows only some of them everybody still has a neighbour.
        self.assertTrue(self.joined(self.land(c, pins=[pin("reg-1", .1, .1), pin("reg-2", .9, .4), pin("reg-3", .5, .9)])))

    FILE = {"s1": {"id": "a", "x": .1, "y": .5, "near": ["s2"], "people": 9000, "port": True}, "s2": {"id": "b", "x": .2, "y": .5, "near": ["s1"], "people": 4000, "port": False},
            "s3": {"id": "c", "x": .9, "y": .5, "near": [], "people": 300, "port": True}, "s4": {"id": "d", "x": .8, "y": .1, "near": [], "people": 1000, "port": False}}

    def test_a_map_makers_file_is_read_and_not_guessed(self):
        c = camp(*(region(i) for i in "abcd"), **made(**self.FILE))
        got = self.land(c, pins=[pin(i, n / 10, .5) for n, i in enumerate("abcd")])
        self.assertEqual(got["land"]["touch"], [["a", "b", "land"], ["a", "c", "sea"]], "an island with a harbour is reached by sea, one without touches nobody")
        self.assertEqual([(p["size"], p["coast"]) for p in got["land"]["places"]], [("large", True), ("middling", False), ("tiny", True), ("small", False)])
        self.assertEqual(got["guesses"]["a"], {"size": "file", "coast": "file", "touch": {"b": "file", "c": "guess"}})
        # A file brought in before its borders were read, and a region of the DM's own beside one that has them.
        older = copy.deepcopy(self.FILE)
        for s in older.values():
            for k in ("near", "people", "port"):
                s.pop(k)
        self.assertEqual(self.land(camp(*(region(i) for i in "abcd"), **made(**older)))["guesses"]["a"], {"size": "guess", "coast": "guess", "touch": {"b": "guess"}})
        more = self.land(camp(*(region(i) for i in "abcde"), **made(**self.FILE)), pins=[pin("e", .12, .5), pin("a", .1, .5), pin("b", .2, .5)])
        self.assertEqual({k: v for k, v in more["guesses"]["e"]["touch"].items() if k in "ab"}, {"a": "pins", "b": "pins"})
        self.assertEqual(more["guesses"]["a"]["touch"]["b"], "file", "what the file says is not taken back by a pin")

    def test_what_the_dm_puts_right_holds(self):
        c = camp(region("a"), region("b", heldBy="f"), region("c"), region("d"), factions=[faction("f")], worldHistory={"land": {
            "places": {"a": {"size": "large", "coast": True}, "b": {"wild": True}, "c": {"wild": True, "size": "huge"}, "gone": {"size": "tiny"}},
            "touch": {"a|b": False, "a|d": True, "a|gone": True, "a|c": True}}})
        got = self.land(c, pins=[pin(i, n / 10, .5) for n, i in enumerate("abcd")])
        self.assertEqual([p["id"] for p in got["land"]["places"]], ["a", "b", "d"], "only land that nobody holds can be empty")
        self.assertEqual((got["land"]["places"][0]["size"], got["land"]["places"][0]["coast"]), ("large", True))
        self.assertEqual(got["land"]["touch"], [["a", "d", "land"], ["b", "d", "land"]])
        self.assertEqual(got["guesses"]["a"], {"size": "you", "coast": "you", "touch": {"d": "you"}})
        self.assertEqual([r["wild"] for r in got["all"]], [False, False, True, False])

    def test_how_factions_stand_is_read_from_their_ties(self):
        tie = lambda to, words, feeling=0, kind="factions": {"id": words, "to": {"kind": kind, "id": to}, "words": words, "way": "both", "feeling": feeling}
        regions = [region("a", heldBy="f1"), region("b", heldBy="f2"), region("c", heldBy="f3"), region("d", heldBy="f4")]
        who = lambda f1=(), f2=(), **more: camp(*regions, factions=[faction("f1", ties=list(f1)), faction("f2", ties=list(f2)), faction("f3"), faction("f4"), faction("f5")], **more)
        ties = lambda c: self.land(c)["land"].get("ties")
        self.assertIsNone(ties(who()), "nothing said, nothing sent")
        self.assertEqual(ties(who([tie("f2", " At war  with. ", -2), tie("f3", "allied with", 2), tie("f4", "rival of", -1)])), [["f1", "f2", "war"], ["f1", "f3", "ally"], ["f1", "f4", "rival"]])
        self.assertEqual(ties(who([tie("f2", "allied with", 2)], [tie("f1", "at war with", -2)])), [["f1", "f2", "war"]], "the strongest of several")
        self.assertEqual(ties(who([tie("f2", "allied with", 2)], [tie("f1", "owes", -1)])), [["f1", "f2", "ally"]], "what is known goes before a guess")
        got = self.land(who([tie("f2", "was once at war with", -1), tie("f3", "owes", 0), tie("f4", "adores", 2)]))["stands"]
        self.assertEqual([(s["b"], s["how"], s["from"]) for s in got], [("f2", "rival", "guess"), ("f4", "ally", "guess")], "no war is made out of words nobody knows")
        # Not of one that holds nothing, a person, itself, or what nobody can read.
        self.assertIsNone(ties(who([tie("f5", "at war with"), tie("f2", "at war with", kind="people"), tie("f1", "at war with"), None, {"to": 7}, {"to": {"kind": "factions", "id": "f2"}}])))
        # The DM's own word goes before the tie, and "none" is a word too.
        said = lambda how: {"worldHistory": {"land": {"stand": {"f1|f2": how}}}}
        self.assertIsNone(ties(who([tie("f2", "at war with")], **said("none"))))
        self.assertEqual(ties(who(**said("war"))), [["f1", "f2", "war"]])
        self.assertIsNone(ties(who(**said("love"))))
        sent = self.land(who(**said("war")))["land"]
        self.assertEqual(world_bridge.checked(sent)["ties"], sent["ties"], "the server takes it as it is")

    def test_it_is_said_when_two_at_war_do_not_touch(self):
        c = camp(region("a", heldBy="f1"), region("b"), region("c", heldBy="f2"), factions=[faction("f1"), faction("f2")],
                 worldHistory={"land": {"stand": {"f1|f2": "war"}, "touch": {"a|b": True, "b|c": True, "a|c": False}}})
        self.assertEqual([s["touch"] for s in self.land(c)["stands"]], [False])
        c["worldHistory"]["land"]["touch"]["a|c"] = True
        self.assertEqual([s["touch"] for s in self.land(c)["stands"]], [True])

    def test_forty_go_and_the_smallest_stay(self):
        c = camp(*(region(f"r{i:02}") for i in range(45)), worldHistory={"land": {"places": {"r44": {"size": "large"}, "r00": {"size": "tiny"}}}})
        got = self.land(c)
        ids = [p["id"] for p in got["land"]["places"]]
        self.assertEqual((len(ids), got["left"], "r44" in ids, "r00" in ids, len(got["all"])), (40, 5, True, False, 45))
        self.assertTrue(self.joined(got))

    def test_putting_right_and_asking_leave_each_other_alone(self):
        asked = {"years": 300, "ends": 699, "seed": 7, "names": [], "rules": "r-1", "mine": True, "mark": "m1"}
        got = node("""const l = await import(app + '/core/world-land.js'); const c = { id: 'c', regions: [], note: 'x' }; const out = []; const keep = () => out.push(structuredClone(c.worldHistory ?? null));
          l.setPlace(c, 'a', { size: 'tiny' }); keep(); out.push(h.askedOf(c));
          h.remember(c, g.asked); keep(); out.push(h.askedOf(c));
          l.setPlace(c, 'a', { coast: true }); l.setTouch(c, 'b', 'a', false); l.setTouch(c, 'b', 'c', true); keep();
          l.forgetPlace(c, 'a'); keep(); l.forgetPlace(c, 'c'); keep();
          const only = {}; l.setPlace(only, 'a', { wild: true }); l.forgetPlace(only, 'a'); out.push(only);
          const odd = { worldHistory: 7 }; l.setTouch(odd, 'a', 'b', true); out.push(structuredClone(odd)); h.remember(odd, g.asked); out.push(Object.keys(c)); return out;""", asked=asked)
        self.assertEqual(got[0], {"land": {"places": {"a": {"size": "tiny"}}}})
        self.assertIsNone(got[1], "nothing was made yet")
        self.assertEqual(got[2], {**asked, "land": {"places": {"a": {"size": "tiny"}}}})
        self.assertEqual(got[3], asked)
        self.assertEqual(got[4]["land"], {"places": {"a": {"size": "tiny", "coast": True}}, "touch": {"a|b": False, "b|c": True}})
        self.assertEqual(got[5], {**asked, "land": {"touch": {"b|c": True}}})
        self.assertEqual(got[6], asked)
        self.assertEqual(got[7:9], [{}, {"worldHistory": {"land": {"touch": {"a|b": True}}}}])
        self.assertEqual(got[9], ["id", "regions", "note", "worldHistory"])

    def test_a_kept_line_of_mine_is_never_one_of_the_made_up_world(self):
        line = {"at": 700, "kind": "war", "subject": "f1", "other": "f2", "line": "Kesh went to war with Birch.", "who": ["f1", "f2"], "says": "ab12"}
        told = {"seed": 7, "names": [], "mine": True, "years": 300, "ends": 699}
        got = node("""const page = (made, e = g.line) => ({ kind: 'event', year: 499, parts: [{ id: 'p', text: e.line, who: 'party' }], fromHistory: h.markOf(e, made) });
          const up = { ...g.told, mine: undefined }; const now = { ...g.line, line: 'New Kesh went to war with Birch.' };
          return [h.markOf(g.line, g.told), [[g.told, g.told], [g.told, up], [up, g.told], [up, up]].map(([a, b]) => Boolean(h.keptAs([page(a)], now, b)))];""", line=line, told=told)
        self.assertEqual(got, [{**line, "seed": 7, "names": [], "mine": True}, [True, False, False, True]])

    def test_a_line_that_says_the_opposite_is_not_the_kept_one(self):
        """Two regions, and then one of them put right: with the same seed the war comes in the same year, and the other side wins it."""
        self.addCleanup(world_history._last.clear)
        place = lambda i, size: {"id": f"r{i}", "name": f"Land {i}", "power": None, "size": size, "terrain": "forest", "coast": False}
        make = lambda seed, size: world_history.make(seed, 300, land={"places": [place(1, size), place(2, "middling")], "powers": [], "touch": [["r1", "r2", "land"]]})
        other = None
        for seed in range(1, 12):
            one, two = make(seed, "large"), make(seed, "tiny")
            by = lambda made: {(e["at"], e["subject"], e["other"]): e for e in made["events"] if e["kind"] == "peace"}
            other = next(((one, two, e, by(two)[key]) for key, e in by(one).items() if key in by(two) and by(two)[key]["line"] != e["line"]), None)
            if other:
                break
        self.assertIsNotNone(other)
        one, two, kept, now = other
        got = node("""const page = { id: 'p', kind: 'event', year: 1, parts: [{ id: 'x', text: g.kept.line, who: 'party' }], fromHistory: h.markOf(g.kept, g.one) };
          return [[g.kept, g.one], [g.now, g.two]].map(([e, made]) => [Boolean(h.keptAs([page], e, made)), h.keptOtherwise([page], e, made)?.id ?? null]);""",
                   kept=kept, now=now, one={**one, "ends": 900, "events": []}, two={**two, "ends": 900, "events": []})
        self.assertEqual(got, [[True, None], [False, "p"]])

    def test_the_map_with_the_regions_is_read_whatever_lies_on_the_table(self):
        pins = lambda *ids: [{"id": f"p{i}", "linkKind": "region", "linkId": i, "x": .1, "y": .2} for i in ids]
        town = {"id": "t", "linkKind": "page", "linkId": "x", "regionId": "b", "x": .3, "y": .3}
        world, cave, old = ({"id": "world", "w": 1, "h": 1, "createdAt": "2", "pins": pins("a", "b")}, {"id": "cave", "w": 1, "h": 1, "createdAt": "1", "pins": [town, None]},
                            {"id": "old", "w": 1, "h": 1, "createdAt": "1", "pins": pins("a", "gone", "gone2")})
        got = node("""const l = await import(app + '/core/world-land.js');
          return [[], [null], [g.cave, g.world, g.old], [g.old, g.world, g.cave], [g.cave, g.old]].map((all) => ['world', 'cave', null].map((mapId) => l.mapOfRegions(all, { ...g.c, mapId })?.id ?? null));""",
                   c=camp(region("a"), region("b")), world=world, cave=cave, old=old)
        self.assertEqual(got, [[None] * 3, [None] * 3, ["world"] * 3, ["world"] * 3, ["old"] * 3])

    def test_an_id_with_the_line_between_two_in_it_is_of_one_border(self):
        got = node("""const l = await import(app + '/core/world-land.js'); const c = g.c; l.setTouch(c, 'a', 'b|c', true); const one = l.landOf(c, g.given).guesses;
          const was = ['a', 'b|c', 'a|b', 'c'].map((id) => l.isRighted(c, id)); l.forgetPlace(c, 'c'); l.forgetPlace(c, 'a|b'); const left = structuredClone(c.worldHistory); l.forgetPlace(c, 'b|c');
          return [one['a'].touch['b|c'], one['a|b'].touch.c ?? null, was, left, c.worldHistory ?? null];""",
                   c=camp(region("a"), region("b|c"), region("a|b"), region("c")), given={"pins": [pin(i, n / 10, .5) for n, i in enumerate(("a", "a|b", "b|c", "c"))], "towns": []})
        self.assertEqual(got, ["you", None, [True, True, False, False], {"land": {"touch": {"a|b%7Cc": True}}}, None])

    def test_who_is_named_that_no_player_has_heard_of(self):
        c = camp(region("r1", "Salt March"), region("r2", "Deep Fen", shown=False), region("r3", "Aldmark"), region("here", "Nook", shown=False),
                 factions=[faction("f1", "Salt", public=False), faction("f2", "Aldmark", public=False), faction("f3", "The Crown"), faction("f4", "Kingdom of Aldmark", public=False)], currentRegionId="here")
        def ask(text, subject="", other="", mine=True, c=c):
            page = {"kind": "event", "parts": [{"id": "p", "text": text, "who": "dm"}], "fromHistory": {"at": 1, "kind": "war", "subject": subject, "other": other, **({"mine": True} if mine else {})}}
            return [x["name"] for x in node("return h.unheardIn(g.page, g.c);", page=page, c=c)]
        self.assertEqual(ask("The Crown took salt march.", "f3", "r1"), [], "Salt is a part of a name they know, and so is one that two share")
        self.assertEqual(ask("War came to DEEP  Fen, and Salt paid."), ["Salt", "Deep Fen"])
        self.assertEqual(ask("The Saltings and Aldmark fell at Nook."), [])
        self.assertEqual(ask("The Kingdom of Aldmark's banner."), ["Kingdom of Aldmark"])
        self.assertEqual(ask("A town they used to call Ald fell.", "f4", "r2"), ["Kingdom of Aldmark", "Deep Fen"], "by what it is about, whatever it says")
        # The third one in a line is neither its subject nor its other, and may have another name by now, or be gone.
        whole = lambda *who, text="Salt March opened the gates to The Crown, and went back to Old Aldmark at the peace.", was=None: node("return h.unheardIn(g.page, g.c);", c=c, page={
            "kind": "event", "parts": [{"id": "p", "text": text, "who": "dm"}], "fromHistory": {"at": 1, "kind": "taking", "subject": "r1", "other": "f3", "mine": True, "who": list(who), "line": was or text}})
        self.assertEqual(whole("r1", "f3", "f4"), [{"what": "faction", "name": "Kingdom of Aldmark"}])
        self.assertEqual(whole("r1", "f3", "f9"), [{"what": "gone", "name": ""}])
        self.assertEqual(whole("r1", "f3", "f9", was="Another line."), [], "what the DM wrote anew is theirs")
        self.assertEqual(whole("r1", "f3"), [])
        self.assertEqual(ask("Something.", "f4", mine=False), [], "there the subject is a name of the made-up world")
        self.assertEqual(ask("Deep Fen flooded.", mine=False), ["Deep Fen"])
        self.assertEqual(node("return [h.unheardIn({ kind: 'event', parts: [{ text: 'Deep Fen' }] }, g.c), h.unheardIn({ fromHistory: {} }, null)];", c=c), [[], []], "the DM's own lines are theirs")


@unittest.skipUnless(shutil.which("node"), "node is not here")
class TheRows(unittest.TestCase):
    """A land as the page makes it, worked by the engine itself, and the rows as the DM first sees them."""

    def rows(self, events):
        return node("const f = h.folded(g.events, true); return [...f.great, ...f.rest].map((r) => r.words || '');", events=events)

    def rows_of(self, many):
        terrains = ["forest", "mountain", "swamp", "coast", "desert", "urban"]
        held = lambda i: {"heldBy": f"f{i % max(1, many // 3)}"} if i % 3 else {}
        c = camp(*(region(f"reg-{i}", f"Land {i}", terrain=terrains[i % 6], **held(i)) for i in range(many)), factions=[faction(f"f{i}") for i in range(max(1, many // 3))])
        land = node("const l = await import(app + '/core/world-land.js'); return l.landOf(g.c).land;", c=c)
        self.addCleanup(world_history._last.clear)
        for seed in range(1, 5):
            with self.subTest(places=many, seed=seed):
                made = world_history.make(seed, 300, land=land)
                self.assertEqual((made["mine"], made["faults"], made["names"]), (True, 0, []))
                rows = self.rows(made["events"])
                self.assertTrue(0 < len(rows) <= 25, len(rows))
                self.assertNotRegex(" ".join(rows), r"Waste|delv|houses|blood|other line|of one kind")

    def test_three_places(self):
        self.rows_of(3)

    def test_eight_places(self):
        self.rows_of(8)

    def test_thirty_two_places(self):
        self.rows_of(32)

    def test_the_words_are_true_of_a_land(self):
        e = lambda kind, n=12, rank=2: [{"at": i, "rank": rank, "kind": kind, "subject": f"r{i}", "other": "", "line": "x"} for i in range(n)]
        for kind, want in (("colonial", "12 ages of learning began"), ("ships", "12 times the way to other lands was opened"), ("great gathering", "12 great storms"), ("food from abroad", "12 changes in who feeds whom"),
                           ("settled", "12 times land was left or settled"), ("academy raised", "12 regions raised academies"), ("walls ruined", "12 regions lost their walls")):
            self.assertEqual(self.rows(e(kind)), [want])
        self.assertEqual(self.rows(e("taking", 20, 1)), ["20 times a region opened its gates"])


def answer(body, mark="m1", more=(), ends="a"):
    """The server's answer about a land, in the agreed form. What it says follows what was sent."""
    land = body["land"]
    names = {x["id"]: x["name"] for x in land["places"] + land["powers"]}
    who = list(dict.fromkeys(p["power"] or p["id"] for p in land["places"]))
    a, b = (who * 2)[:2]
    e = lambda at, rank, kind, about, subject, line, other="": {"at": at, "year": at - 900 + body["years"], "rank": rank, "kind": kind, "about": about, "subject": subject,
                                                               "other": other, "secret": False, "line": line, "causes": [], "who": [x for x in (subject, other) if x], "says": f"{kind} {ends}"}
    told = [e(700, 1, "war", "war", a, f"{names[a]} went to war with {names[b]}.", b), e(720, 2, "sickness", "land", land["places"][0]["id"], f"A sickness came to {land['places'][0]['name']}."),
            e(730, 3, "market raised", "realm", land["places"][0]["id"], f"{land['places'][0]['name']} raised a market."), *more]
    return {"seed": body["seed"], "years": body["years"], "names": [], "mine": True, "land": mark, "realms": [names[i] for i in who], "rules": "r-1",
            "events": [x for x in told if body["small"] or x["rank"] < 3], "left_out": 0 if body["small"] else 1, "faults": 0, "check": "x"}


REGIONS = [region("r1", "Salt March", terrain="swamp"), region("r2", "District 9", heldBy="f1"), region("r3", "Hale", heldBy="f2", terrain="coast"), region("r4", "Deep Fen", shown=False), region("r5", "Oum")]
FACTIONS = [faction("f1", "House: North", ties=[{"id": "t", "to": {"kind": "factions", "id": "f2"}, "words": "at war with", "way": "both", "feeling": -2}]), faction("f2", "The Ropewalk", public=False)]


class MyRegions(Screens):
    HERE = ".world-history-panel"

    def setUp(self):
        super().setUp()
        self.keep("campaigns", camp(*REGIONS, factions=FACTIONS))
        self.host()
        self.mark, self.asked, self.ends = "m1", [], "a"

    def story_page(self, width=None, stub=True):
        page = self.page(role="dm", last="kim", token=self.dm)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        if width:
            page.set_viewport_size({"width": width, "height": 800})

        def reply(route):
            body = json.loads(route.request.post_data)
            self.asked.append(body)
            if "land" in body:
                route.fulfill(json=answer(body, self.mark, ends=self.ends))
            else:
                line = {"at": 700, "year": 100, "rank": 1, "kind": "war", "about": "war", "subject": "Amber", "other": "Birch", "secret": False, "line": "Amber went to war with Birch.", "causes": []}
                route.fulfill(json={"seed": body["seed"], "years": body["years"], "names": [], "realms": ["Amber", "Birch"], "rules": "r-1", "events": [line], "left_out": 0, "faults": 0, "check": "x"})
        if stub:
            page.route("**/api/world/history", reply)
        page.goto(f"{self.base}/#dm-story")
        page.wait_for_selector(f"{self.HERE} button:visible")
        return page

    def key(self, page, name):
        return page.locator(f"{self.HERE} [data-keep='worldhistory:{name}']")

    def on(self, page):
        return page.evaluate("() => document.activeElement.dataset.keep || document.activeElement.tagName")

    def history(self):
        return self.disk("campaigns", "c").get("worldHistory")

    def test_made_kept_renamed_and_there_again(self):
        before = self.disk("campaigns", "c")
        page = self.story_page()
        self.assertEqual(self.key(page, "whose:mine").get_attribute("aria-pressed"), "true")
        self.assertEqual(self.key(page, "realms").count(), 0, "their names are in the campaign")
        self.key(page, "seed").fill("7")
        self.key(page, "years").fill("300")
        self.key(page, "ends").fill("699")
        self.key(page, "make").click()
        self.shows(page, "300 years of Salt March, House: North, The Ropewalk, Deep Fen, Oum, from year 400 to 699.", self.HERE)
        sent = self.asked[0]
        self.assertEqual(sorted(sent), ["land", "seed", "small", "years"])
        self.assertEqual([p["id"] for p in sent["land"]["places"]], ["r1", "r2", "r3", "r4", "r5"])
        self.came(self.history, {"years": 300, "ends": 699, "seed": 7, "names": [], "rules": "r-1", "mine": True, "mark": "m1"})
        self.key(page, "keep:700:war:r1:f1").click()
        self.shows(page, "Kept", self.HERE)
        kept = [p for p in self.get("/api/pages?kind=event", token=self.dm).body if "fromHistory" in p]
        self.assertEqual(kept[0]["fromHistory"], {"at": 700, "kind": "war", "subject": "r1", "other": "f1", "seed": 7, "names": [], "line": "Salt March went to war with House: North.", "mine": True,
                                                  "who": ["r1", "f1"], "says": "war a"})
        now = self.disk("campaigns", "c")
        drop = lambda c: {k: v for k, v in c.items() if k not in ("worldHistory", "updatedAt", "voice")}
        self.assertEqual(drop(now), drop(before), "nothing else of the campaign is touched")
        page.close()
        now["regions"][0]["name"] = "Sugar March"
        self.keep("campaigns", now)
        page = self.story_page()
        self.shows(page, "300 years of Sugar March", self.HERE)
        self.assertEqual(self.key(page, "keep:700:war:r1:f1").inner_text(), "Kept")
        self.assertIn("Sugar March went to war", page.inner_text(self.HERE))
        self.assertNotIn("have changed since", page.inner_text(self.HERE), "a new name is no change")
        self.assertEqual([self.key(page, k).input_value() for k in ("years", "ends", "seed")], ["300", "699", "7"])
        # The made-up world of the same seed has a war in that year too, and it is not this one.
        self.key(page, "whose:made-up").click()
        self.assertEqual(page.locator(f"{self.HERE} ol").count(), 0, "the other list waits")
        self.key(page, "make").click()
        self.shows(page, "Amber went to war", self.HERE)
        self.assertEqual(self.key(page, "keep:700:war:Amber:Birch").inner_text(), "Keep")
        self.came(lambda: "mine" in self.history(), False)
        page.close()
        page = self.story_page()
        self.shows(page, "Amber went to war", self.HERE)
        self.assertEqual(self.key(page, "whose:made-up").get_attribute("aria-pressed"), "true", "it stays on that choice")
        self.assertEqual(page.crashed, [])

    def test_the_page_and_the_engine_itself_agree(self):
        self.addCleanup(world_history._last.clear)
        page = self.story_page(stub=False)
        self.key(page, "seed").fill("4")
        self.key(page, "make").click()
        page.locator(f"{self.HERE} .world-history-rows > li").first.wait_for(timeout=60000)
        said = page.inner_text(self.HERE)
        self.assertIn("300 years of", said)
        self.assertNotIn("changed since", said)
        mark = self.history()["mark"]
        self.assertRegex(mark, r"^[0-9a-f]{12}$")
        page.locator(f"{self.HERE} [data-keep^='worldhistory:keep:']").first.click()
        self.shows(page, "Kept", self.HERE)
        (kept,) = [p["fromHistory"] for p in self.get("/api/pages?kind=event", token=self.dm).body if "fromHistory" in p]
        self.assertTrue({kept["subject"], kept["other"]} <= {"", *(x["id"] for x in REGIONS + FACTIONS)}, kept)
        # A new name, and it comes back as the same one.
        now = self.disk("campaigns", "c")
        page.close()
        for x in now["regions"] + now["factions"]:
            x["name"] += " the Second"
        self.keep("campaigns", now)
        page = self.story_page(stub=False)
        page.locator(f"{self.HERE} .world-history-rows > li").first.wait_for(timeout=60000)
        said = page.inner_text(self.HERE)
        self.assertIn("the Second", said)
        self.assertNotIn("changed since", said)
        self.assertEqual(page.locator(f"{self.HERE} [data-keep^='worldhistory:keep:']").first.inner_text(), "Kept")
        self.assertEqual((self.history()["mark"], page.crashed), (mark, []))

    def test_a_correction_that_was_not_saved_is_not_shown(self):
        page = self.story_page()
        self.key(page, "land").click()
        self.key(page, "land:r1").click()
        self.cut(page)
        self.key(page, "land:r1:size").select_option("large")
        self.until(page, "() => !document.querySelector('#toast').hidden")
        self.until(page, "(s) => document.querySelector(s).value === 'middling'", f"{self.HERE} [data-keep='worldhistory:land:r1:size']")
        self.assertIn("Salt March: middling", self.key(page, "land:r1").inner_text())
        self.assertIsNone(self.history())

    def test_regions_that_changed_are_said(self):
        self.keep("campaigns", {**self.disk("campaigns", "c"), "worldHistory": {"years": 300, "ends": 699, "seed": 7, "names": [], "rules": "r-1", "mine": True, "mark": "m0"}})
        page = self.story_page()
        self.shows(page, "Your regions have changed since you made this history", self.HERE)
        self.assertEqual(self.history()["mark"], "m0", "opening it writes nothing")
        self.key(page, "make").click()
        self.came(lambda: self.history()["mark"], "m1")
        self.until(page, "(s) => !document.querySelector(s).innerText.includes('have changed since')", self.HERE)

    def test_what_it_goes_by_is_shown_and_put_right(self):
        page = self.story_page()
        self.assertEqual(page.locator(f"{self.HERE} button:visible").count(), 4, "few things to press at first sight")
        fold = self.key(page, "land")
        fold.focus()
        page.keyboard.press("Enter")
        self.shows(page, "decide who trades with whom and who fights whom", self.HERE)
        self.assertEqual((self.on(page), fold.get_attribute("aria-expanded")), ("worldhistory:land", "true"))
        self.assertIn("Hale: middling, on the coast", self.key(page, "land:r3").inner_text())
        self.key(page, "land:r1").focus()
        page.keyboard.press("Enter")
        self.assertEqual(self.on(page), "worldhistory:land:r1")
        self.shows(page, "a guess", ".world-land-card")
        self.shows(page, "Nobody holds it, so it stands for itself.", ".world-land-card")
        # Its size.
        self.key(page, "land:r1:size").select_option("large")
        self.came(self.history, {"land": {"places": {"r1": {"size": "large"}}}})
        self.shows(page, "yours", ".world-land-card")
        self.assertIn("Salt March: large", self.key(page, "land:r1").inner_text())
        # The coast, by the keyboard, which stays where it is.
        self.assertEqual(self.key(page, "land:r1:coast").locator("option:checked").inner_text(), "Not on the coast", "no is said too")
        self.key(page, "land:r1:coast").focus()
        page.keyboard.press("ArrowUp")
        self.came(lambda: self.history()["land"]["places"]["r1"]["coast"], True)
        self.until(page, "(s) => document.querySelector(s).value === 'yes'", f"{self.HERE} [data-keep='worldhistory:land:r1:coast']")
        self.assertEqual(self.on(page), "worldhistory:land:r1:coast")
        # A neighbour less: what was pressed is gone, and the keyboard goes back to the row.
        off = page.locator(".world-land-near button")
        gone, many = off.first.get_attribute("data-keep").rsplit(":", 1)[1], off.count()
        off.first.focus()
        page.keyboard.press("Enter")
        self.came(lambda: self.history()["land"]["touch"], {"|".join(sorted(("r1", gone))): False})
        self.until(page, "(n) => document.querySelectorAll('.world-land-near button').length === n", many - 1)
        self.until(page, "() => document.activeElement.dataset.keep === 'worldhistory:land:r1'")
        # And there again, as the DM's own word.
        self.key(page, "land:r1:who").select_option(gone)
        self.key(page, "land:r1:add").click()
        self.came(lambda: list(self.history()["land"]["touch"].values()), [True])
        self.until(page, "(n) => document.querySelectorAll('.world-land-near button').length === n", many)
        self.assertEqual(self.key(page, "land:r1:who").input_value(), "")
        # Nobody lives there: only where nobody holds it.
        self.key(page, "land:r1:wild").click()
        self.shows(page, "Salt March: nobody lives here", self.HERE)
        self.assertEqual(self.key(page, "land:r1:size").count(), 0)
        self.key(page, "land:r2").click()
        self.shows(page, "Held by House: North.", ".world-land-card")
        self.assertEqual((self.key(page, "land:r2:wild").count(), page.locator(".world-land-card").count()), (0, 1), "one region is open at a time")
        # All of it back.
        self.key(page, "land:r1").click()
        self.key(page, "land:r1:back").click()
        self.came(self.history, None)
        self.until(page, "() => document.activeElement.dataset.keep === 'worldhistory:land:r1'")
        self.assertEqual(self.disk("campaigns", "c")["regions"], REGIONS)
        self.assertEqual(self.asked, [], "nothing is worked until the DM says so")
        self.assertEqual(page.crashed, [])

    def test_how_they_stand_is_shown_confirmed_and_told(self):
        page = self.story_page(stub=False)
        self.addCleanup(world_history._last.clear)
        self.shows(page, "At war today: House: North and The Ropewalk.", self.HERE)
        self.key(page, "seed").fill("4")
        self.key(page, "make").click()
        page.locator(".world-history-stands li").first.wait_for(timeout=60000)
        card = page.inner_text(".world-history-stands")
        self.assertIn("How things stand in year", card)
        self.assertRegex(card, r"House: North and The Ropewalk are at war\. Since year \d+\.")
        self.assertLessEqual(page.locator(".world-history-stands li").count(), 6)
        self.shows(page, "Still on", ".world-history-rows")
        # Put right: they are allies. The tie is not touched, and the list says that it is another one by now.
        self.key(page, "land").click()
        self.shows(page, 'you wrote "at war with"', ".world-land-stands")
        self.key(page, "stand:f1|f2").select_option("ally")
        self.came(lambda: self.history()["land"], {"stand": {"f1|f2": "ally"}})
        self.shows(page, "What the history goes by has changed since this list was made", self.HERE)
        self.shows(page, "yours", ".world-land-stands")
        self.assertNotIn("At war today", page.inner_text(self.HERE))
        self.assertEqual(self.disk("campaigns", "c")["factions"], FACTIONS)
        self.key(page, "make").click()
        self.until(page, "(s) => !document.querySelector(s).innerText.includes('are at war')", self.HERE)
        self.key(page, "stand:f1|f2:back").click()
        self.came(lambda: "land" in self.history(), False)
        self.until(page, "() => document.activeElement.dataset.keep === 'worldhistory:stand:f1|f2'")
        self.assertEqual(page.crashed, [])

    def test_how_two_stand_can_be_said_without_a_tie(self):
        self.keep("campaigns", camp(*REGIONS, factions=[faction("f1", "North"), faction("f2", "Ropewalk")]))
        page = self.story_page(width=360)
        self.assertNotIn("At war today", page.inner_text(self.HERE))
        self.key(page, "land").click()
        self.shows(page, "No tie says that two of them are at war, rivals or allies", self.HERE)
        self.key(page, "stand:add").click()
        self.until(page, "() => document.querySelector('#toast').innerText.includes('Choose two factions first')")
        self.key(page, "stand:one").select_option("f2")
        self.key(page, "stand:two").select_option("f1")
        self.key(page, "stand:add").click()
        self.came(lambda: (self.history() or {}).get("land"), {"stand": {"f1|f2": "war"}})
        self.shows(page, "At war today: North and Ropewalk.", self.HERE)
        wide = page.evaluate("(s) => { const p = document.querySelector(s); return [p.scrollWidth - p.clientWidth, document.documentElement.scrollWidth - innerWidth]; }", self.HERE)
        self.assertLessEqual(max(wide), 0)
        # An answer with nothing to say of today has no heading.
        self.key(page, "make").click()
        self.shows(page, "300 years of", self.HERE)
        self.assertNotIn("How things stand", page.inner_text(self.HERE))
        self.assertEqual(self.asked[0]["land"]["ties"], [["f1", "f2", "war"]])
        self.assertEqual(page.crashed, [])

    def test_a_correction_goes_to_the_server_and_is_not_lost_by_making(self):
        page = self.story_page()
        self.key(page, "make").click()
        self.shows(page, "300 years of", self.HERE)
        self.assertNotIn("Make it again, and", page.inner_text(self.HERE))
        self.key(page, "land").click()
        self.key(page, "land:r5").click()
        self.key(page, "land:r5:wild").click()
        self.shows(page, "What the history goes by has changed since this list was made", self.HERE)
        self.assertEqual(self.history()["seed"], self.asked[0]["seed"], "the asking is still there")
        # The small things are of the list that is here.
        self.key(page, "small").click()
        self.shows(page, "raised a market", self.HERE)
        self.assertEqual(self.asked[1], {**self.asked[0], "small": True})
        self.key(page, "make").click()
        self.until(page, "(s) => !document.querySelector(s).innerText.includes('has changed since this list')", self.HERE)
        self.assertEqual([p["id"] for p in self.asked[2]["land"]["places"]], ["r1", "r2", "r3", "r4"])
        self.came(lambda: (self.history()["land"], self.history()["mine"]), ({"places": {"r5": {"wild": True}}}, True))
        self.assertEqual(page.crashed, [])

    def test_the_pins_on_the_dms_map_are_read(self):
        self.world_map()
        # The party is in a cave: its map lies on the table, and the world above is as it was.
        self.keep("maps", {"id": "cave", "name": "Cave", "campaignId": "c", "image": "data:image/png;base64,AA", "w": 100, "h": 100, "pins": []})
        self.keep("campaigns", {**self.disk("campaigns", "c"), "mapId": "cave"})
        page = self.story_page()
        self.key(page, "land").click()
        self.key(page, "land:r2").click()
        self.shows(page, "from your pins", ".world-land-near")
        self.assertEqual(page.locator(".world-land-near li .grow").all_inner_texts(), ["Hale from your pins", "Salt March from your pins"])
        self.key(page, "make").click()
        self.shows(page, "300 years of", self.HERE)
        self.assertEqual([t[:2] for t in self.asked[0]["land"]["touch"]], [["r1", "r2"], ["r2", "r3"], ["r3", "r4"], ["r4", "r5"]])

    def world_map(self):
        at = {"r1": .1, "r2": .3, "r3": .5, "r4": .7, "r5": .9}
        self.keep("maps", {"id": "m", "name": "World", "campaignId": "c", "image": "data:image/png;base64,AA", "w": 100, "h": 100,
                           "pins": [{"id": i, "x": x, "y": .5, "kind": "location", "linkKind": "region", "linkId": i, "label": i} for i, x in at.items()]})

    def test_maps_that_cannot_be_read_are_said_and_read_again(self):
        self.world_map()
        down = [True]
        routed = lambda page: page.route("**/api/maps/m", lambda r: r.fulfill(status=500, json={"error": "no"}) if down[0] else r.continue_())
        page = self.story_page()
        routed(page)
        page.reload()
        self.shows(page, "Your maps could not be read", self.HERE)
        self.key(page, "land").click()
        self.key(page, "land:r2").click()
        self.assertNotIn("from your pins", page.inner_text(self.HERE))
        down[0] = False
        self.key(page, "make").click()
        self.shows(page, "300 years of", self.HERE)
        self.assertEqual([t[:2] for t in self.asked[-1]["land"]["touch"]], [["r1", "r2"], ["r2", "r3"], ["r3", "r4"], ["r4", "r5"]])
        self.shows(page, "from your pins", ".world-land-near")
        self.assertNotIn("could not be read", page.inner_text(self.HERE))
        self.assertEqual(page.crashed, [])

    def test_a_line_that_came_out_otherwise_can_be_kept_too(self):
        page = self.story_page()
        self.key(page, "make").click()
        self.key(page, "keep:700:war:r1:f1").click()
        self.until(page, "(s) => document.querySelector(s).innerText === 'Kept'", f"{self.HERE} [data-keep='worldhistory:keep:700:war:r1:f1']")
        self.assertNotIn("says something else", page.inner_text(self.HERE))
        self.ends = "b"
        self.key(page, "make").click()
        self.shows(page, 'The line you kept of this says something else: "Salt March went to war with House: North."', self.HERE)
        again = self.key(page, "keep:700:war:r1:f1")
        self.assertEqual((again.inner_text(), again.get_attribute("aria-disabled")), ("Keep", None))
        again.click()
        self.came(lambda: sorted(p["fromHistory"]["says"] for p in self.get("/api/pages?kind=event", token=self.dm).body if "fromHistory" in p), ["war a", "war b"])
        self.assertEqual(page.crashed, [])

    def test_few_regions_none_and_none_that_is_lived_in(self):
        self.keep("campaigns", camp(*REGIONS[:2], factions=FACTIONS))
        page = self.story_page()
        self.shows(page, "With 2 places the history will be thin", self.HERE)
        page.close()
        self.keep("campaigns", camp(REGIONS[0], worldHistory={"land": {"places": {"r1": {"wild": True}}}}))
        page = self.story_page()
        self.key(page, "make").click()
        self.until(page, "() => document.querySelector('#toast').innerText.includes('Nobody lives in any of your regions')")
        page.close()
        self.keep("campaigns", camp())
        page = self.story_page()
        self.shows(page, "Add regions on Campaign, and the history can be of your own.", self.HERE)
        self.assertEqual((self.key(page, "whose:mine").count(), self.key(page, "land").count(), self.key(page, "realms").count()), (0, 0, 1))
        page.close()
        # A history that was of regions, and they are gone: that is said, and nobody is asked for it.
        self.keep("campaigns", {**camp(), "worldHistory": {"years": 300, "ends": 699, "seed": 7, "names": [], "rules": "r-1", "mine": True, "mark": "m1"}})
        page = self.story_page()
        self.shows(page, "The history you made was of your regions", self.HERE)
        self.assertEqual(self.asked, [])
        self.assertEqual(page.crashed, [])

    def test_forty_five_regions_on_a_narrow_window(self):
        long = "The Most Serene and Everlasting Principality of Upper and Lower Wexingborough-on-the-Water"
        self.keep("campaigns", camp(*(region(f"r{i:02}", f"{long} {i}" if i % 9 == 0 else f"Land {i:02}") for i in range(45))))
        page = self.story_page(width=360)
        self.assertEqual(page.locator(f"{self.HERE} button:visible").count(), 4)
        self.shows(page, "5 regions are left out, the smallest", self.HERE)
        self.key(page, "land").click()
        self.assertEqual(page.locator(".world-land-rows > li").count(), 40)
        self.key(page, "land:all").click()
        self.assertEqual(page.locator(".world-land-rows > li").count(), 45)
        self.assertTrue(self.on(page).startswith("worldhistory:land:r"))
        names = page.locator(".world-land-rows > li > button").all_inner_texts()
        self.assertLess(next(i for i, n in enumerate(names) if n.startswith(f"{long} 9:")), next(i for i, n in enumerate(names) if n.startswith(f"{long} 18:")))
        self.key(page, "land:r09").click()
        wide = page.evaluate("(s) => { const p = document.querySelector(s); return [p.scrollWidth - p.clientWidth, document.documentElement.scrollWidth - innerWidth]; }", self.HERE)
        self.assertLessEqual(max(wide), 0)
        unnamed = page.evaluate("(s) => [...document.querySelectorAll(`${s} :is(button, select, input)`)].filter((n) => !(n.ariaLabel || n.innerText || n.labels?.length)).length", self.HERE)
        self.assertEqual(unnamed, 0)
        self.key(page, "make").click()
        self.shows(page, "300 years of 40 realms, from", self.HERE)
        self.assertEqual(len(self.asked[0]["land"]["places"]), 40)

    def test_a_line_about_who_they_have_not_heard_of_asks_first(self):
        line = lambda i, text, subject, other="", **more: {"id": i, "campaignId": "c", "kind": "event", "name": "", "shown": False, "year": 641, "createdAt": "2026-12-20T10:00:00.000Z",
                                                           "parts": [{"id": "pt", "text": text, "who": "party"}], "fromHistory": {"at": 700, "kind": "war", "subject": subject, "other": other, "seed": 7, "names": [], "line": text, "mine": True}, **more}
        self.keep("pages", line("pg-hid", "The Ropewalk went to war with the people of Deep Fen.", "f2", "r4"))
        self.keep("pages", line("pg-ok", "House: North went to war with the people of Oum.", "f1", "r5"))
        self.keep("pages", line("pg-gone", "Hale laid siege to Oum, which Vell held.", "r5", "r3", fromHistory={"at": 800, "kind": "siege", "subject": "r5", "other": "r3", "seed": 7, "names": [],
                                "line": "Hale laid siege to Oum, which Vell held.", "mine": True, "who": ["r5", "r3", "f9"], "says": "x"}))
        page = self.story_page()
        page.evaluate("() => { window.asked = []; window.confirm = (said) => { window.asked.push(said); return false; }; }")
        asked = lambda: page.evaluate("() => window.asked")
        page.locator("[data-keep='event:show:pg-hid']").click()
        page.wait_for_timeout(300)
        self.assertEqual(len(asked()), 1)
        self.assertIn("the faction The Ropewalk and the region Deep Fen", asked()[0])
        self.assertFalse(self.disk("pages", "pg-hid")["shown"])
        page.locator("[data-keep='event:show:pg-ok']").click()
        self.came(lambda: self.disk("pages", "pg-ok")["shown"], True)
        self.assertEqual(len(asked()), 1, "of what they know nothing is asked")
        # Of one that is gone from the campaign nobody can tell, so it asks.
        page.locator("[data-keep='event:show:pg-gone']").click()
        self.until(page, "() => window.asked.length === 2")
        self.assertIn("no longer in your campaign", asked()[1])
        page.evaluate("() => { window.asked.length = 1; }")
        # In the World book: the switch of the page, and Reveal under its text.
        page.locator("[data-event='pg-hid']").get_by_text("Change", exact=True).click()
        page.locator("[data-keep='book:shown:true']").click()
        page.wait_for_timeout(300)
        self.assertEqual(len(asked()), 2)
        page.locator(".book-pane").get_by_role("button", name="Reveal", exact=False).first.click()
        page.locator(".book-pane .reveal-choice").get_by_text("Reveal to everybody").click()
        page.wait_for_timeout(300)
        self.assertEqual((len(asked()), self.disk("pages", "pg-hid")["shown"]), (3, False))
        self.assertEqual(page.crashed, [])

    def test_no_player_is_sent_what_was_put_right(self):
        self.keep("campaigns", {**self.disk("campaigns", "c"), "worldHistory": {"land": {"places": {"r4": {"size": "tiny"}}, "stand": {"f1|f2": "war"}}}})
        kim = self.seat("Kim", claim="kim")
        for path in ("/api/campaigns", "/api/campaigns/c"):
            raw = json.dumps(self.get(path, token=kim).body)
            self.assertIn("Drowned Bell", raw)
            self.assertNotIn("worldHistory", raw)

    def test_a_line_does_not_give_its_reason_twice(self):
        page = self.story_page(stub=False)
        war = {"at": 800, "year": 200, "rank": 1, "kind": "war", "about": "war", "subject": "r1", "other": "f2", "secret": False,
               "line": "Salt March went to war with The Ropewalk, an old rival.", "causes": ["an old rivalry", "near-equal strength"]}
        page.route("**/api/world/history", lambda r: r.fulfill(json=answer(json.loads(r.request.post_data), more=[war])))
        self.key(page, "make").click()
        self.shows(page, "an old rival. Because: near-equal strength.", self.HERE)

    def test_from_a_dropped_map_to_a_line_the_players_see(self):
        """Nothing stands in for anything here: the map maker's file, the page, the server and the engine, as an evening has them."""
        self.addCleanup(world_history._last.clear)
        told = parts()
        for i, near, rural in ((1, [2], 90), (2, [1, 3], 40), (3, [2], 5)):
            told["states"][i].update(neighbors=near, rural=rural, urban=5)
        self.keep("campaigns", {**CAMPAIGN, "day": 400})
        page = self.page(role="dm", last="kim", token=self.dm)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.set_viewport_size({"width": 1366, "height": 768})
        page.goto(f"{self.base}/#dm-screen/campaign/world")
        page.wait_for_selector(".heights-host button:visible")
        page.evaluate(DROP, [["veld.map", "", b64(as_map(told))]])
        page.click("[data-keep='world:go']")
        self.came(lambda: [r["name"] for r in self.disk("campaigns", "c")["regions"]], ["Salt March", "Aldmark", "Brinefell", "Corrow"])
        page.evaluate("() => { location.hash = '#dm-story'; }")
        page.wait_for_selector(f"{self.HERE} button:visible")
        # The file is read and not guessed, and the DM puts two things right.
        self.key(page, "land").click()
        ids = {r["name"]: r["id"] for r in self.disk("campaigns", "c")["regions"]}
        self.key(page, f"land:{ids['Aldmark']}").click()
        self.assertIn("Aldmark: large", self.key(page, f"land:{ids['Aldmark']}").inner_text())
        self.shows(page, "Brinefell from the map file", ".world-land-near")
        self.key(page, f"land:{ids['Aldmark']}:who").select_option(ids["Corrow"])
        self.key(page, f"land:{ids['Aldmark']}:add").click()
        self.shows(page, "Corrow yours", ".world-land-near")
        self.key(page, "land:r1").click()
        self.key(page, "land:r1:wild").click()
        self.shows(page, "Salt March: nobody lives here", self.HERE)
        before = self.disk("campaigns", "c")
        # Made by the engine, and it names only what is in the campaign.
        self.key(page, "seed").fill("2")
        self.key(page, "make").click()
        rows = page.locator(f"{self.HERE} .world-history-rows > li")
        rows.first.wait_for(timeout=60000)
        self.came(lambda: self.history()["seed"], 2)
        names = ("Aldmark", "Brinefell", "Corrow")
        for line in rows.locator(".grow").all_inner_texts():
            self.assertTrue(any(n in line for n in names), line)
            self.assertNotRegex(line, r"Zq|Salt March|Waste|[Dd]ust")
        drop = lambda c: {k: v for k, v in c.items() if k not in ("worldHistory", "updatedAt", "voice")}
        self.assertEqual(drop(self.disk("campaigns", "c")), drop(before), "nothing else of the campaign is touched")
        self.assertEqual(self.history()["land"], before["worldHistory"]["land"])
        # A line kept, and then the faction in it gets another name.
        keep = page.locator(f"{self.HERE} [data-keep^='worldhistory:keep:'][aria-label*='Kingdom of Aldmark']").first
        key = keep.get_attribute("data-keep")
        keep.click()
        self.until(page, "(k) => document.querySelector(`[data-keep='${k}']`).innerText === 'Kept'", key)
        page.close()
        now = self.disk("campaigns", "c")
        for x in now["regions"] + now["factions"]:
            x["name"] = x["name"].replace("Aldmark", "Vell 9")
        self.keep("campaigns", now)
        page = self.story_page(stub=False)
        again = page.locator(f"{self.HERE} [data-keep='{key}']")
        again.wait_for(timeout=60000)
        self.assertEqual(again.inner_text(), "Kept")
        said = page.inner_text(f"{self.HERE} ol.world-history-rows")
        self.assertIn("Kingdom of Vell 9", said)
        self.assertNotIn("Aldmark", said)
        self.assertNotIn("changed since", page.inner_text(self.HERE))
        # No player has heard of that faction yet: it asks, and then the line is theirs, and nothing else.
        page.evaluate("() => { window.asked = []; window.confirm = (said) => { window.asked.push(said); return window.asked.length > 1; }; }")
        (kept,) = [p for p in self.get("/api/pages?kind=event", token=self.dm).body if "fromHistory" in p]
        show = page.locator(f"[data-keep='event:show:{kept['id']}']")
        show.click()
        self.until(page, "() => window.asked.length === 1")
        self.assertFalse(self.disk("pages", kept["id"])["shown"])
        show.click()
        self.came(lambda: self.disk("pages", kept["id"])["shown"], True)
        self.assertIn("the faction Kingdom of Vell 9", page.evaluate("() => window.asked")[1])
        kim = self.seat("Kim", claim="kim")
        theirs = json.dumps(self.get("/api/pages?kind=event", token=kim).body)
        self.assertIn(kept["fromHistory"]["line"][:40], theirs)
        self.assertNotIn("fromHistory", theirs)
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
