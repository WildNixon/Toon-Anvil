"""The DM's own regions as a world of the world engine: tools/world_bridge.py.

What they hold: every line names only what is the DM's and is true of any world of fantasy; a new name changes names
and nothing else; what is sent is checked before any work is done; and the made-up world is as it was.

The lands here are made up, with names that are hard on purpose: numbers, colons, quotes, an emoji, letters that run
the other way, and the same name on a region and on who holds it.
"""
from __future__ import annotations

import copy
import json
import re
import time
import unittest
from unittest import mock

from tests._harness import LiveServer
import world_bridge
import world_history

NAMES = ["District 9", "House: North", "Québec d'Ör", "\"Quoted\" {p} \\1", "Foxfire \U0001f98a", "\u05d0\u05e8\u05e5", "iron hills", "Zqpabc", "X" * 200,
         "The Teeth", "Kesh", "Varrow"]
POWERS = ["the 7 Banners", "Kesh", "Merchant Princes"]
# What is the engine's own and nobody else's: its setting, its made-up realms and materials, and its words for its parts.
SETTING = re.compile(r"waste|delv|dust|colonial|refin|squall|craft that|lesser|great ship|shipyard|charts?\b|province|the DM|Zq[prz]|None|"
                     r"\b(?:amber|birch|cedar|dune|elm|flint|gorse|heath|blue salt|soft tin|ember passage|pale reach|north|south|east|west)\b", re.I)


def land_of(n, held=(0, None, 1, None, 2), wide=3, touch=True, names=NAMES):
    """`n` places in rows of `wide`, each touching the next and the one below it; the first row lies by the sea."""
    sizes, lands = list(world_bridge.SIZES), list(world_bridge.TERRAIN)
    places = [{"id": f"r-{i:02}", "name": names[i] if i < len(names) else f"Place {i}", "size": sizes[(i * 3 + 2) % 4],
               "power": None if held[i % len(held)] is None else f"f-{held[i % len(held)]}",
               "terrain": lands[(i * 7) % len(lands)], "coast": i < wide} for i in range(n)]
    pairs = [[f"r-{i:02}", f"r-{i + 1:02}", "sea" if i == 1 else "land"] for i in range(n - 1) if i % wide < wide - 1]
    pairs += [[f"r-{i + wide:02}", f"r-{i:02}", "land"] for i in range(n - wide)]
    used = {p["power"] for p in places}
    return {"places": places, "powers": [{"id": f"f-{k}", "name": name} for k, name in enumerate(POWERS) if f"f-{k}" in used],
            "touch": pairs if touch else []}


def without(text, land):
    """The text with the DM's names out of it."""
    names = sorted({" ".join(x["name"].split()) for x in land["places"] + land["powers"]}, key=len, reverse=True)
    for name in names:
        text = text.replace(name, "@").replace(name[0].upper() + name[1:], "@")
    return text


class WhatIsTold(unittest.TestCase):
    """Whole histories of 900 years."""
    LANDS = (("one place", land_of(1), (1,)), ("two", land_of(2), (1, 2, 3)), ("three, nobody's", land_of(3, held=(None,)), (1, 2, 3)),
             ("three, one power's", land_of(3, held=(1,)), (1,)), ("five that touch nobody", land_of(5, touch=False), (1,)),
             ("twelve", land_of(12), (1, 2, 3)), ("eight in a row", land_of(8, held=(0, 1), wide=8), (1, 2)))

    def test_every_line_is_the_dms_own_and_true_of_any_world(self):
        kinds = set()
        for what, sent, seeds in self.LANDS:
            land = world_bridge.checked(sent)
            ids = {x["id"] for x in land["places"] + land["powers"]}
            for seed in seeds:
                run, rulings, teller = world_bridge.begin(land, seed)
                run.to(900, rulings)
                events = run.told()
                told = teller.told(events)
                with self.subTest(what, seed=seed):
                    self.assertEqual(run.faults, [])
                    self.assertTrue(told)
                    # A word of the engine that nobody has read is not passed on. Here none may be met.
                    self.assertEqual([e["line"] for e in events if not teller.line(e)], [])
                    self.assertEqual([c for e in events for part in e["causes"] for c in part.split("; ") if not teller.cause(c, e)], [])
                    which = [(e["year"], e["kind"], e["subject"], e["other"]) for e in told]
                    self.assertEqual(len(which), len(set(which)), "a kept line is known by these four")
                sieges = {(e["year"], e["subject"]) for e in told if e["kind"] == "siege"}
                for e in told:
                    kinds.add(e["kind"])
                    if " in the siege" in e["line"]:
                        self.assertTrue({(e["year"], e["subject"]), (e["year"] - 1, e["subject"])} & sieges, e["line"])
                    # Everybody whose name stands in the line is in `who`, or has the same name as one who is.
                    self.assertLessEqual(set(e["who"]), ids)
                    self.assertTrue(e["who"])
                    self.assertEqual(without(e["line"], land), without(e["line"], {"places": [x for x in land["places"] + land["powers"] if x["id"] in e["who"]], "powers": []}))
                    said = " / ".join([e["line"], *e["causes"]])
                    bare = without(said, land)
                    self.assertIsNone(SETTING.search(bare), said)
                    self.assertNotRegex(bare, r"\d|\{|people of the people|  |@, which (?:the people of )?@ held.*@, which", said)
                    self.assertEqual(e["line"][0], e["line"][0].upper())
                    self.assertTrue(e["line"].endswith("."))
                    self.assertIn(e["subject"], ids)
                    if e["kind"] != "choice":
                        self.assertIn(e["other"], ids | {""})
        self.assertLessEqual({"war", "peace", "battle", "siege", "walls raised", "failed harvest", "sickness", "choice", "ships", "colonial"}, kinds)
        self.assertFalse(kinds & {"route", "delvers", "refining", "fleet", "crossing", "lesser craft", "dust surge", "ships lost", "marriage"})

    def test_a_new_name_or_another_order_is_the_same_history(self):
        land = land_of(8)
        other = copy.deepcopy(land)
        for k, x in enumerate(other["places"] + other["powers"]):
            x["name"] = f"<<{k}>>"
        for rows in other.values():
            rows.reverse()
        other["touch"] = [[b, a, how] for a, b, how in other["touch"]]
        one, two = world_history.make(3, 900, small=True, land=land), world_history.make(3, 900, small=True, land=other)
        self.assertEqual((one["check"], one["land"]), (two["check"], two["land"]))
        self.assertEqual(len(one["events"]), len(two["events"]))
        new = {x["id"]: x["name"] for x in other["places"] + other["powers"]}
        old = {x["id"]: x["name"] for x in land["places"] + land["powers"]}
        first = {name: new[key] for key, name in old.items()}
        def renamed(line):
            for name in sorted(first, key=len, reverse=True):
                line = line.replace(name, first[name]).replace(name[0].upper() + name[1:], first[name])
            return line

        for a, b in zip(one["events"], two["events"]):
            self.assertEqual({**a, "line": "", "causes": "", "told": ""}, {**b, "line": "", "causes": "", "told": ""})
            self.assertEqual(renamed(a["line"]), b["line"])
            self.assertEqual([renamed(s) for s in a.get("told", [])], b.get("told", []))
        self.assertTrue(any(e.get("told") for e in one["events"]))
        self.assertEqual(one["towns"], two["towns"])

    def test_every_sentence_of_the_engine_has_one_of_ours(self):
        from worldengine import campaign, choices, relations, towns, trade, weather
        teller = world_bridge.Teller(world_bridge.checked(land_of(8)), [])
        a, d = list(teller.realm)[:2]
        p, q = list(teller.place)[:2]
        says = lambda kind, line, causes=("by chance",): teller.line({"kind": kind, "line": line, "subject": p, "other": a, "year": 5, "causes": causes})
        for words in [t[1] for t in relations.TERMS] + [relations.AGAIN]:
            self.assertTrue(says("war", words.format(a=a, d=d)), words)
        for words in [*relations.PEACE, *relations.WON.values()]:
            self.assertTrue(says("peace", words.format(a=a, d=d)), words)
        self.assertTrue(says("claim pressed", relations.OFFER.format(a=a, d=d)))
        for kind, lines in (("battle", campaign.FOUGHT), ("siege", [campaign.SIEGE]), ("retreat", [campaign.RETREAT]), ("taking", [campaign.TAKING])):
            for words in lines:
                self.assertTrue(says(kind, words.format(a=a, d=teller.over[p]["token"], p=p)), words)
        for thing in choices.THINGS[:6] + choices.THINGS[7:]:              # a yard for great ships is never raised
            for why in [*choices.WHY.values(), choices.ALL, choices.TOGETHER, choices.SPARE, choices.ONLY]:
                self.assertTrue(says("choice", choices.told(a, thing, [why])), (thing, why))
        for k, kind in enumerate(towns.KINDS[:-1]):
            for what, whys in (("raised", (towns.WHY[k], towns.CHOSE)), ("mended", (towns.WHY[k], towns.CHOSE)),
                               ("ruined", (towns.SIEGE, towns.SICK, towns.HUNGER, towns.NEGLECT))):
                for why in whys:
                    if (k, why) != (towns.WALLS, towns.WHY[0]):            # walls are the choices' own (towns.py)
                        self.assertTrue(says(f"{kind} {what}", "", (why,)), (kind, what, why))
        for cause, line in trade.WHY[1:]:
            self.assertTrue(teller.cause(cause.format(a=a, b=d), {}), cause)
            self.assertTrue(says("trade cut", f"Food from {q} no longer comes to {p}: {line.format(a=a, b=d)}."), line)
        for line, kind in ((f"People from {q}, where land was short, settled {p}, which lay empty.", "settled"),
                           (f"The last people of {p} were gone, and it lay empty: the cause was hunger.", "emptied")):
            self.assertTrue(says(kind, line))
        self.assertEqual(says("war", "Something new happened."), "", "what nobody has read is not told")
        self.assertEqual(says("lesser craft", f"{a} found a lesser craft that needs no Waste."), "")
        self.assertEqual(says("yard raised", "", ("the realm chose it",)), "")
        self.assertIn("the rains kept away", weather.WHY)


class WhatComesAfterAWar(unittest.TestCase):
    """The end of a history is the campaign's own day, and there everybody holds what the DM says."""

    def setUp(self):
        self.addCleanup(world_history._last.clear)
        self.land = land_of(3, held=(0, 1, 2))

    def wars(self, seed, years):
        told = world_history.make(seed, years, small=True, land=self.land)["events"]
        return [[e for e in told if e["kind"] == kind] for kind in ("war", "peace", "taking")]

    def test_no_war_is_on_in_the_last_year(self):
        # A longer history shows when a war begins; then one is asked for that would end in the next year.
        late = [(seed, at[-1] + 1) for seed in (1, 2, 3, 4) for at in [[e["at"] for e in self.wars(seed, 1100)[0] if e["at"] > 900]] if at]
        self.assertGreater(len(late), 1)
        for seed, years in late:
            with self.subTest(seed=seed, years=years):
                war, peace, taken = self.wars(seed, years)
                self.assertNotIn(years - 1, [e["at"] for e in war])
                self.assertTrue(war)
                self.assertEqual(len(war), len(peace))
                self.assertTrue(all(e["line"].endswith("at the peace.") for e in taken))

    def test_a_war_without_a_battle_says_so(self):
        seen = set()
        land = world_bridge.checked(self.land)
        k, m = list(world_bridge.Teller(land, []).realm)[:2]
        place = world_bridge._token("p", next(p["id"] for p in land["places"] if p["power"] == world_bridge.Teller(land, []).realm[m]["id"]))
        event = lambda kind, year, subject, other, line: {"kind": kind, "year": year, "subject": subject, "other": other, "line": line, "causes": ["by chance"]}
        war = event("war", 7, k, m, f"{k} went to war with {m}, its rival, to humble it.")
        peace = lambda year: event("peace", year, k, m, f"{k} prevailed over {m}, and peace was made. A truce stands between them.")
        fight = event("battle", 8, place, k, f"{k} came against {m} at {place}, and had the field.")
        for events, quiet in (([war, peace(9)], True), ([war, fight, peace(9)], False), ([war, fight, peace(9), {**war, "year": 20}, peace(21)], True), ([peace(9)], False)):
            last = world_bridge.Teller(land, []).told(events)[-1]
            self.assertEqual(last["line"].endswith("peace was made. It never came to a battle. A truce followed."), quiet, last["line"])
            seen.add(last["says"])
        self.assertEqual(len(seen), 2, "and it is another line than that of a war that was fought")


def at_war(*ties, n=8, held=(0, 1, 2)):
    return {**land_of(n, held=held), "ties": [[f"f-{a}", f"f-{b}", how] for a, b, how in ties]}


class ItEndsInToday(unittest.TestCase):
    """The wars, rivals and allies of the DM's own day, which the last year of the history is."""

    def setUp(self):
        self.addCleanup(world_history._last.clear)

    def fights(self, got, land, war):
        """The years in which the two of this war met in it."""
        holder = {p["id"]: p["power"] for p in land["places"]}
        return [e["year"] for e in got["events"] if e["kind"] in world_bridge.FIGHTS and e["year"] > war["year"]
                and {e["other"], holder[e["subject"]]} == {war["subject"], war["other"]}]

    def check(self, seeds, land, wars):
        for seed in seeds:
            with self.subTest(seed=seed):
                got = world_history.make(seed, 300, land=land)
                today = [e for e in got["events"] if e.get("today")]
                self.assertEqual({frozenset((e["subject"], e["other"])) for e in today}, {frozenset(w) for w in wars})
                self.assertEqual(len(today), len(wars), "each begins once")
                for war in today:
                    self.assertTrue(290 < war["year"] < 300 and war["causes"], war)
                    self.assertTrue(self.fights(got, land, war), war["line"])
                # After its beginning there is no peace of those two, and nobody else is at war in the last year.
                last = {}
                for e in got["events"]:
                    if e["kind"] in ("war", "peace"):
                        last[frozenset((e["subject"], e["other"]))] = e
                self.assertEqual({pair for pair, e in last.items() if e["kind"] == "war"}, {frozenset(w) for w in wars})
                # Who holds what is as the campaign has it: each place that fell is its holder's again.
                for e in got["events"]:
                    if e["kind"] == "taking":
                        self.assertRegex(e["line"], r"(at the peace|won the town back|soon free again)\.$")
                self.assertEqual([s["at"] for s in got["stands"] if s["kind"] == "war"], sorted(e["at"] for e in today))
                self.assertEqual(got["faults"], 0)

    def test_a_war_of_today_is_still_on_and_was_fought_in_ten_seeds(self):
        self.check(range(1, 11), at_war((0, 1, "war"), (1, 2, "ally")), [("f-0", "f-1")])

    def test_between_two_places_of_their_own(self):
        self.check(range(1, 11), at_war((0, 1, "war"), n=3), [("f-0", "f-1")])

    def test_two_wars_at_once(self):
        self.check(range(1, 11), at_war((0, 1, "war"), (0, 2, "war"), (1, 2, "rival"), n=12, held=(0, None, 1, None, 2)), [("f-0", "f-1"), ("f-0", "f-2")])

    def test_a_war_that_comes_to_no_blows_is_given_a_battle(self):
        """The last way, when it was begun in five other years in vain."""
        with mock.patch.object(world_bridge, "TRIES", 0):
            land = at_war((0, 1, "war"))
            got = world_history.make(1, 300, land=land)
            self.assertTrue(self.fights(got, land, next(e for e in got["events"] if e.get("today"))))
            self.assertEqual(got["faults"], 0)

    def test_it_does_not_begin_twice(self):
        """In these seeds the engine's own war of the same two fell into the years before it."""
        self.check((231, 385, 390, 402, 450), at_war((0, 1, "war"), n=3), [("f-0", "f-1")])

    def test_every_one_of_many_wars_was_fought(self):
        land = at_war((0, 1, "war"), (0, 2, "war"), (1, 2, "war"), n=12, held=(0, None, 1, None, 2))
        self.check(range(1, 7), land, [("f-0", "f-1"), ("f-0", "f-2"), ("f-1", "f-2")])

    def test_no_siege_is_on_when_the_peace_was_made_this_year(self):
        stands = world_history.make(5, 1198, land=land_of(8))["stands"]
        self.assertEqual([s["kind"] for s in stands if s["kind"] in ("siege", "truce")], ["truce"])

    def test_two_that_do_not_touch_are_at_war_all_the_same(self):
        land = {**at_war((0, 1, "war"), n=3, held=(0, None, 1)), "touch": [["r-00", "r-01", "land"], ["r-01", "r-02", "land"]]}
        got = world_history.make(1, 300, land=land)
        (war,) = [e for e in got["events"] if e.get("today")]
        self.assertEqual(self.fights(got, land, war), [])
        self.assertEqual([s["kind"] for s in got["stands"]][:1], ["war"])

    def test_allies_of_today_fought_no_war_lately(self):
        for seed in range(1, 6):
            got = world_history.make(seed, 300, land=at_war((0, 1, "ally"), (0, 2, "ally"), (1, 2, "ally"), n=3))
            self.assertEqual([e["line"] for e in got["events"] if e["kind"] == "war" and e["year"] > 300 - world_bridge.TODAY[0]], [])

    def test_the_card_is_short_and_says_only_what_is_so(self):
        most = at_war(*((a, b, "war") for a in range(3) for b in range(a)), n=12)
        for seed, land in [(s, x) for s in (1, 2, 3) for x in (most, land_of(12))]:
            got = world_history.make(seed, 300, land=land)
            self.assertLessEqual(len(got["stands"]), 6)
            known = {x["id"] for x in land["places"] + land["powers"]}
            for s in got["stands"]:
                self.assertTrue(s["line"].endswith(".") and set(s["who"]) <= known, s)
                self.assertIsNone(SETTING.search(without(s["line"], land)), s["line"])
        self.assertNotIn("war", [s["kind"] for s in got["stands"]], "nobody said that two are at war")

    def test_without_ties_it_is_the_history_it_was(self):
        land = land_of(8)
        self.assertEqual(world_bridge.mark_of(world_bridge.checked(land)), world_bridge.mark_of(world_bridge.checked({**land, "ties": []})))
        self.assertNotEqual(world_bridge.mark_of(world_bridge.checked(land)), world_bridge.mark_of(world_bridge.checked({**land, "ties": [["f-1", "f-0", "war"]]})))
        self.assertEqual(world_bridge.checked({**land, "ties": [["f-1", "f-0", "war"], ["f-0", "f-1", "war"]]})["ties"], [["f-0", "f-1", "war"]])

    def test_what_is_refused(self):
        for ties, words in (([["f-0", "f-9", "war"]], "was not sent"), ([["f-0", "f-0", "war"]], "with itself"), ([["f-0", "f-1", "love"]], "at war, rivals or allies"),
                            ([["f-0", "f-1", "war"], ["f-1", "f-0", "ally"]], "in two ways"), ([["f-0", "f-1"]], "two ids"), ([["f-0", "f-1", {}]], "two ids"), ("x", ""), ([None], "two ids")):
            with self.subTest(ties=ties), self.assertRaises(ValueError) as caught:
                world_bridge.checked({**land_of(8), "ties": ties})
            self.assertIn(words, str(caught.exception))


class TheWords(unittest.TestCase):
    """Who holds a place, and how that is said."""

    def setUp(self):
        self.land = world_bridge.checked({
            "places": [{"id": "a", "name": "vale", "power": "k", "size": "small", "terrain": "forest", "coast": False},
                       {"id": "b", "name": "Marrow", "power": None, "size": "small", "terrain": "forest", "coast": False},
                       {"id": "c", "name": "Kesh", "power": "k", "size": "small", "terrain": "forest", "coast": False}],
            "powers": [{"id": "k", "name": "Kesh"}], "touch": [["a", "b", "land"]]})
        self.teller = world_bridge.Teller(self.land, [])
        self.at = {p["id"]: mark for mark, p in self.teller.place.items()}
        self.kesh, self.free = (next(m for m, r in self.teller.realm.items() if r["id"] == key) for key in ("k", "b"))

    def said(self, kind, line, **more):
        event = {"kind": kind, "line": line, "subject": "", "other": "", "year": 7, "causes": ["by chance"], **more}
        return [e["line"] for e in self.teller.told([event, *more.pop("after", [])])][0]

    def test_land_that_nobody_holds_stands_for_itself(self):
        k, f = self.kesh, self.free
        self.assertEqual(self.said("siege", f"{k} sat down before {self.at['b']}, which {f} holds."), "Kesh laid siege to Marrow.")
        self.assertEqual(self.said("war", f"{k} went to war with {f} over what {f} holds and {k} claims."),
                         "Kesh went to war with the people of Marrow over Marrow, which Kesh claimed.")
        self.assertEqual(self.said("war", f"{f} went to war with {k}, its rival, to humble it."), "The people of Marrow went to war with Kesh, an old rival.")
        self.assertEqual(self.said("battle", f"{k} came against {f} at {self.at['b']}, and had the field."),
                         "Kesh fought the people of Marrow and won the field.")

    def test_a_held_place_names_its_holder_but_not_twice(self):
        k, f = self.kesh, self.free
        self.assertEqual(self.said("siege", f"{f} sat down before {self.at['a']}, which {k} holds."), "The people of Marrow laid siege to vale, which Kesh held.")
        self.assertEqual(self.said("siege", f"{f} sat down before {self.at['c']}, which {k} holds."), "The people of Marrow laid siege to Kesh.")

    def test_a_sentence_begins_with_a_capital(self):
        self.assertEqual(self.said("hunger", f"{self.at['a']} went hungry year upon year, for the harvests had failed."),
                         "Vale went hungry year upon year, for the harvests had failed.")

    def test_a_place_that_fell_goes_back_only_when_there_was_a_peace(self):
        fell = {"kind": "taking", "subject": self.at["a"], "other": self.free, "year": 7, "causes": ["by chance"],
                "line": f"{self.at['a']} opened its gates to {self.free} when its food was gone; only the DM's word can make it {self.free}'s."}
        peace = {"kind": "peace", "subject": self.kesh, "other": self.free, "causes": ["by chance"],
                 "line": f"{self.kesh} and {self.free} made peace with nothing won. A truce stands between them."}
        line = lambda *after: world_bridge.Teller(self.land, []).told([fell, *after])[0]["line"]
        self.assertEqual(line(), "Vale opened the gates to the people of Marrow when the food was gone.")
        self.assertEqual(line({**peace, "year": 5}), line(), "the peace of an earlier war")
        self.assertEqual(line({**peace, "year": 9}), "Vale opened the gates to the people of Marrow when the food was gone, and went back to Kesh at the peace.")

    def test_a_peace_is_not_said_to_come_from_what_spoke_against_it(self):
        """Nor from what the war was about, which the engine gives last."""
        from worldengine import relations
        k, f, names = self.kesh, self.free, [self.kesh, self.free]

        def why(lead, won, people=(100, 100)):
            event = {"kind": "peace", "subject": k, "other": f, "year": 7, "line": relations.PEACE[0].format(a=k, d=f),
                     "causes": [*relations._why(names, list(people), (*lead, True), 0, 1, won), "an old rivalry"]}
            return self.teller.told([event])[0]["causes"]
        self.assertEqual(why((1, 1), 1), ["Kesh won the field", "the gates of Marrow were opened to Kesh"])
        self.assertEqual(why((-1, -1), 1), ["the luck of Kesh in the peace"])
        self.assertEqual(why((-1, 0), 1, (200, 100)), ["the greater strength of Kesh"])
        self.assertEqual(why((1, 0), 0), ["neither could go on"])
        self.assertEqual(why((0, 0), 0), ["the field was even", "neither could go on"])
        # When all that is left was no reason for it, none is made up: "by chance" is a word of the engine's.
        event = {"kind": "peace", "subject": k, "other": f, "year": 7, "line": relations.PEACE[0].format(a=k, d=f), "causes": ["an old rivalry"]}
        self.assertEqual(self.teller.told([event])[0]["causes"], [])

    def test_a_peace_with_nothing_won_does_not_deny_the_battles(self):
        self.assertEqual(self.said("peace", f"{self.kesh} and {self.free} made peace with nothing won. A truce stands between them."),
                         "Kesh and the people of Marrow made peace, and neither gained anything by it. A truce followed.")

    def test_a_line_says_who_is_in_it_and_what_it_says_of_them(self):
        k, f, a = self.kesh, self.free, self.at["a"]
        one = lambda kind, line, **more: self.teller.told([{"kind": kind, "line": line, "subject": a, "other": f, "year": 7, "causes": ["by chance"], **more}])[0]
        fell = one("taking", f"{a} opened its gates to {f} when its food was gone; only the DM's word can make it {f}'s.")
        self.assertEqual(fell["who"], ["a", "b"])
        siege = one("siege", f"{f} sat down before {a}, which {k} holds.")
        self.assertEqual(siege["who"], ["a", "b", "k"], "the holder too, who is neither subject nor other")
        walls = one("walls raised", "", other="", causes=["the realm chose it"])
        self.assertEqual((walls["line"], walls["who"]), ("Walls were raised in vale by the will of Kesh.", ["a", "k"]))
        self.assertEqual(one("siege", f"{f} sat down before {a}, which {k} holds.")["says"], siege["says"])
        won = {"kind": "peace", "subject": k, "other": f, "year": 9, "causes": ["by chance"]}
        ends = [f"{k} prevailed over {f}, and peace was made. A truce stands between them.", f"{f} held off {k}, and peace was made with nothing conceded. A truce stands between them."]
        self.assertEqual(len({e["says"] for e in self.teller.told([{**won, "line": line} for line in ends])}), 2, "the other side has won")

    def test_where_there_is_no_sky_no_storm_is_told(self):
        land = world_bridge.checked({**land_of(1), "places": [{**land_of(1)["places"][0], "name": "Deep", "power": None, "terrain": "underdark"}]})
        run, _rulings, teller = world_bridge.begin(land, 1)
        zone = next(iter(teller.zone))
        event = {"kind": "failed harvest", "subject": zone, "other": "", "year": 3, "causes": ["the rains kept away"],
                 "line": f"The harvest failed across {zone} because the rains kept away."}
        got = teller.told([event, {**event, "kind": "great gathering", "line": f"The squalls met on their road and stood in a great storm across {zone}."}])
        self.assertEqual([(e["line"], e["causes"], e["subject"]) for e in got],
                         [("The harvest failed across Deep because a blight lay on the crops.", ["a blight lay on the crops"], "r-00")])


class TheWorld(unittest.TestCase):
    """What the engine is given."""

    def test_it_is_made_of_what_was_sent(self):
        land = world_bridge.checked(land_of(8))
        world = world_bridge.world_of(land, 4)
        self.assertEqual(len(world["provinces"]), 8)
        self.assertEqual(len(world["realms"]), 2 + sum(p["power"] is None for p in land["places"]) + 1)
        self.assertEqual((world["routes"], set(world["waste_near"])), ([], {0}))
        near = lambda a, b: world["days"][a * 8 + b]
        self.assertEqual(near(0, 4), min(near(0, 1) + near(1, 4), near(0, 3) + near(3, 4)), "the way goes over places that touch")
        meet = {frozenset(p) for p in world["rivers"]}
        of = [p["realm"] for p in world["provinces"]]
        self.assertEqual(meet, {frozenset((of[a], of[b])) for a, b, _n, _how in world["borders"] if of[a] != of[b]}, "all that touch may meet")
        names = world["realms"] + world["zones"] + [p["name"] for p in world["provinces"]]
        self.assertEqual(len({n.lower() for n in names}), len(names))
        self.assertTrue(all(re.fullmatch("[A-Za-z]{27}", n) for n in names))

    def test_the_weather_goes_by_what_lies_together(self):
        zones = lambda land: world_bridge._zones(land, world_bridge._days(land, -1)[1], -1)
        for n, many in ((1, 1), (3, 1), (8, 2), (32, 4), (40, 4)):
            land = world_bridge.checked(land_of(n, wide=6))
            got = zones(land)
            self.assertEqual(len(got), many, n)
            self.assertEqual(sorted(i for z in got for i in z["places"]), list(range(n)))
        sent = land_of(12)
        sent["touch"] = [row for row in sent["touch"] if "r-11" not in row]
        alone = [z for z in zones(world_bridge.checked(sent)) if z["alone"]]
        self.assertEqual([z["places"] for z in alone], [[11]], "an island has its own")
        self.assertLessEqual(len(zones(world_bridge.checked(land_of(40, touch=False)))), world_bridge.MOST_ZONES)

    def test_nobody_sails_from_a_place_without_a_coast(self):
        sent = land_of(3)
        self.assertEqual([row[2] for row in world_bridge.checked(sent)["touch"]], ["land", "sea"])
        sent["places"][2]["coast"] = False
        self.assertEqual([row[2] for row in world_bridge.checked(sent)["touch"]], ["land", "land"])

    def test_the_mark_is_of_everything_but_the_names(self):
        mark = lambda land: world_bridge.mark_of(world_bridge.checked(land))
        land = land_of(5)
        self.assertRegex(mark(land), "^[0-9a-f]{12}$")
        for key, value in (("size", "tiny"), ("terrain", "urban"), ("coast", False), ("power", None), ("id", "r-99")):
            other = land_of(5, touch=False)
            plain = mark(other)
            other["places"][0][key] = value
            self.assertNotEqual(mark(other), plain, key)
        self.assertNotEqual(mark({**land, "touch": land["touch"][1:]}), mark(land))
        named = copy.deepcopy(land)
        named["places"][0]["name"] = named["powers"][0]["name"] = "Another"
        self.assertEqual(mark(named), mark(land))


class TheFingerprint(unittest.TestCase):
    """A year's numbers are written all at once. The bytes are those of one at a time, or every old check code would change."""

    def test_it_is_the_same_as_one_by_one(self):
        from worldengine import hexes
        rows = ([], [0], (1, -1, 2 ** 63 - 1, -2 ** 63), list(range(-300, 300)))
        for row in rows:
            self.assertEqual(hexes._wholes(row), b"".join(hexes._whole(n) for n in row))
        self.assertEqual(hexes.mark("a", [1, 2], 3), "3034c569fdc9ef748b11388e8fa89aaf0a2d8b50fe0ea407d1619c4a4c15687a")
        for bad, why in (([1, True], TypeError), ([1, 2.0], TypeError), ([2 ** 63], ValueError)):
            with self.assertRaises(why):
                hexes.mark(bad)


class WhatIsRefused(unittest.TestCase):
    def test_in_one_plain_sentence(self):
        def bad(**more):
            return {**land_of(3), "places": [{**land_of(3)["places"][0], **more}, *land_of(3)["places"][1:]]}
        good = land_of(3)
        for land in ([], "x", 3, {}, {"places": []}, {"places": {}}, {"places": [3]}, {**good, "powers": "x"}, {**good, "powers": [None]},
                     {**good, "powers": good["powers"] * 2}, {**good, "places": good["places"] * 2}, {**good, "powers": []},
                     bad(power="nobody"), bad(power=3), bad(power=[]), bad(size="huge"), bad(size=None), bad(size=[]), bad(terrain=4), bad(terrain="x" * 101),
                     bad(coast=1), bad(coast=None), bad(id=""), bad(id=7), bad(id="x" * 101), bad(name=" "), bad(name=None), bad(name="\x01"), bad(name="n" * 201),
                     {**good, "touch": {}}, {**good, "touch": [["r-00", "r-00", "land"]]}, {**good, "touch": [["r-00", "r-77", "land"]]},
                     {**good, "touch": [["r-00", "r-01", "air"]]}, {**good, "touch": [["r-00", "r-01"]]}, {**good, "touch": [["r-00", ["r-01"], "land"]]},
                     {**good, "touch": ["abc"]}, land_of(world_bridge.MOST_PLACES + 1)):
            with self.subTest(str(land)[:150]):
                with self.assertRaises(world_history.Refused) as caught:
                    world_history.make(1, 5, land=land)
                said = str(caught.exception)
                self.assertTrue(said.endswith((".", "is longer.")) and len(said) < 400, said)

    def test_the_most_places_are_taken_and_a_strange_land_is_read_as_another(self):
        land = land_of(world_bridge.MOST_PLACES)
        land["places"][0]["terrain"] = "cheese"
        got = world_bridge.checked(land)
        self.assertEqual((len(got["places"]), got["places"][0]["terrain"]), (40, world_bridge.OTHER_LAND))

    def test_a_name_is_kept_as_it_is_on_one_line(self):
        land = land_of(1)
        for name, kept in (("  Low \n  Hollow ", "Low Hollow"), ("half \ud83e a letter", "half ? a letter"), (NAMES[4], NAMES[4]), ("\U0001f469\u200d\U0001f33e", "\U0001f469\u200d\U0001f33e")):
            land["places"][0]["name"] = name
            got = world_bridge.checked(land)["places"][0]["name"]
            self.assertEqual(got, kept)
            got.encode("utf-8")


class TheAnswer(unittest.TestCase):
    def setUp(self):
        young = mock.patch.object(world_history, "LEAST_WORKED", 1)
        young.start()
        self.addCleanup(young.stop)
        self.addCleanup(world_history._last.clear)

    def test_it_says_whose_it_is_and_the_made_up_one_is_as_it_was(self):
        mine, plain = world_history.make(7, 60, ["Left out"], land=land_of(8)), world_history.make(7, 60)
        self.assertEqual(set(mine) - set(plain), {"mine", "land", "stands", "ruled", "towns", "quiet"})
        self.assertEqual((mine["mine"], mine["names"]), (True, []))
        self.assertEqual(sorted(mine["realms"]), sorted(POWERS + [p["name"] for p in land_of(8)["places"] if p["power"] is None]))
        self.assertEqual(plain["rules"], "world-history-2")
        self.assertNotIn("mine", plain)
        self.assertNotEqual(mine["check"], plain["check"])

    def test_one_history_is_not_given_for_another(self):
        land = land_of(3)
        one = world_history.make(7, 60, small=True, land=land)
        land["places"][0]["name"] = "Anew"
        two = world_history.make(7, 60, small=True, land=land)
        self.assertEqual(one["check"], two["check"])
        self.assertIn("Anew", json.dumps(two["events"]))
        self.assertNotIn("Anew", json.dumps(one["events"]))

    def test_it_is_worked_in_a_process_of_its_own(self):
        here = world_history.make(4, 60, small=True, land=land_of(8))
        world_history._last.clear()
        with mock.patch.object(world_history, "_work", side_effect=AssertionError("worked in the server")):
            self.assertEqual(world_history.make(4, 60, small=True, apart=True, land=land_of(8)), here)

    def test_what_the_engine_says_of_its_own_marks_reaches_nobody(self):
        with mock.patch.object(world_bridge, "begin", side_effect=ValueError("Zqpabc: no")), self.assertRaises(world_history.NotMade) as caught:
            world_history.make(4, 60, land=land_of(2))
        self.assertNotIn("Zq", str(caught.exception))


class TheRoute(LiveServer):
    PATH = "/api/world/history"

    def setUp(self):
        super().setUp()
        TheAnswer.setUp(self)

    def test_the_dm_gets_a_history_of_their_own(self):
        res = self.post(self.PATH, {"seed": 7, "years": 60, "small": True, "land": land_of(5)})
        self.assertEqual((res.status, res.body), (200, world_history.make(7, 60, small=True, land=land_of(5))))
        self.assertEqual(self.post(self.PATH, {"seed": 7, "years": 60, "land": None}).body, world_history.make(7, 60))

    def test_a_bad_or_a_very_large_land_is_refused_at_once(self):
        many = {"id": "x", "name": "y" * 50, "power": None, "size": "small", "terrain": "forest", "coast": True}
        for land in ({"places": []}, {"places": [many] * 20000}, {**land_of(3), "touch": [["r-00", "r-01", "land"]] * 50000}, {**land_of(3), "powers": [many] * 20000},
                     {"places": [{**many, "name": "y" * 2000000}]}):
            began = time.perf_counter()
            res = self.post(self.PATH, {"land": land})
            self.assertEqual(res.status, 400)
            self.assertLess(len(res.body["error"]), 300)
            self.assertLess(time.perf_counter() - began, 5)


if __name__ == "__main__":
    unittest.main()
