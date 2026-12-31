"""Towns: what the
map's page says of a province, buildings that rise and fall in the yearly turn for a named cause, a town's plan that
only grows, and the page and the flat plan the DM reads. Every world, page and town here is made up in the test:
no browser is started, no map is read, no model is asked, and files go to a scratch folder only."""
import json
import math
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

from .helpers import ROOT, TmpCase, captured, fresh_python
from .test_world_turn import book, refused, shipped, told as said

from worldengine import choices, events, land, towns, turn
from worldengine.state import State

K = len(towns.KINDS)
QUICK = {"towns_raise": 5, "towns_mend": 5, "towns_spread": 1, "towns_neglect": 6}      # no draw in when a thing rises
DAY = "2026-12-24"


def play(years, given=None, over=None, seed=7, rulings=None, each=None):
    """The made-up land with `given` lists, each a function of the year, worked under the yearly checker."""
    given = given or {}
    world = {**land.made_up(), "reads": ("holder", *given)}

    def feed(hand):
        for name in sorted(given):
            hand.write(name)[:] = given[name](hand.year)
    edges = {**land.bounds(world), **towns.bounds(world)}
    run = turn.Run(State(0, {**land.lists(world), **towns.lists(world), **{k: given[k](0) for k in sorted(given)}}),
                   [turn.Step("given", feed, writes=sorted(given)), *land.steps(world), *towns.steps(world)], seed,
                   towns.numbers(over={**QUICK, **(over or {})}),
                   check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=edges))
    run.to(years, rulings, each=(lambda y: each(y, run)) if each else None)
    return run


def flat(value, size=24):
    return lambda year: [value] * size


def at(run, province, kind):
    """(state, year it last changed) of a kind in a province."""
    i = province * K + towns.KINDS.index(kind)
    return run.state.lists["built"][i], run.state.lists["built_since"][i]


def town(**more):
    return {"name": "Marrow", "founded": 0, "people": [[0, 300], [400, 5000]], "water": "none", **more}


def fixed(quarters):
    """What of a plan may never change once it is there."""
    return [tuple(q[k] for k in ("name", "kind", "founded", "hectares", "ring", "bearing")) for q in quarters]


class Refuses(TmpCase):
    refused = refused


class TownsAtlas(Refuses):
    PAGE = {"size": 1, "provinces": [
        {"id": "a", "name": "Marrow", "settlement": "Village", "rank": "Town", "fort": 2, "good": "salt", "goodLvl": 4,
         "harbour": 61, "buildings": [["Farms", 3], ["Salt works", 4], ["Harbour", 3], ["Market", 2],
                                      ["Temple of the Lamp", 1], ["School", 2], ["Fort", 2]]},
        {"id": 7, "name": "Sedge", "settlement": "Great city", "fort": 0, "buildings": []},
        {"id": "c", "name": "Tarn"}]}

    def test_the_file_the_switch_and_the_numbers_as_shipped(self):
        shipped(self, towns, ("argparse", "json", "sys"), ("__future__", "pathlib", "html", "", "state"))
        self.assertEqual(next(iter(json.loads((ROOT / towns.FILE).read_text(encoding="utf-8")))), "note")
        self.assertTrue(all(key.startswith("towns_") for key in towns.DEFAULTS))

    def test_a_bad_number_is_refused_by_name_in_the_file_and_in_a_ruling(self):
        (self.tmp / "config").mkdir()
        for text, word in (('{"towns_raise": 0}', "world_towns.json: towns_raise must be a whole number from 1"),
                           ('{"towns_pace": 1.5}', "towns_pace must be a whole number"),
                           ('{"towns_tax": 1}', "world_towns.json: towns_tax is not a number this file has"),
                           ('{"towns_mend": 5}', "towns_mend is less than towns_raise"),
                           ('{"towns_dry": 3, "towns_dry": 4}', "towns_dry is written twice"), ("[]", "must be one {")):
            (self.tmp / towns.FILE).write_text(text, encoding="utf-8")
            self.refused(word, lambda: towns.numbers(self.tmp))
        b = book()
        b.add("number", 3, "Never.", DAY, name="towns_keep", value=2000)
        self.refused("a ruling on the numbers of towns: towns_keep must be", lambda: play(4, rulings=b))

    def test_every_field_the_page_hands_out_is_kept_and_a_missing_one_reads_none(self):
        before = json.dumps(self.PAGE)
        side = towns.atlas(self.PAGE)
        self.assertEqual(json.dumps(self.PAGE), before)                              # the page's answer is not touched
        one, two, three = side["provinces"]
        self.assertEqual({k: v for k, v in one.items() if k != "buildings"},
                         {"id": "a", "name": "Marrow", "fort": "keep", "good": "salt", "good_level": 4, "harbour": 61,
                          "seat": "Town", "size": "Village", "room": 2})
        self.assertEqual([(b["name"], b["level"], b["kind"]) for b in one["buildings"]],
                         [("Farms", 3, "other"), ("Salt works", 4, "workshop"), ("Harbour", 3, "harbour"),
                          ("Market", 2, "market"), ("Temple of the Lamp", 1, "temple"), ("School", 2, "academy"),
                          ("Fort", 2, "walls")])
        self.assertEqual([two[k] for k in ("id", "fort", "room", "buildings", "good")], ["7", "none", 5, [], "none"])
        self.assertEqual({v for k, v in three.items() if k not in ("id", "name")}, {"none"})
        self.assertEqual(towns.atlas({"provinces": []}), {"format": towns.FORMAT, "provinces": []})

    def test_a_field_of_the_wrong_shape_is_refused_by_name(self):
        for word, more in (("Marrow: fort must be a whole number from 0 to 4", {"fort": 5}),
                           ("Marrow: harbour must be a whole number from 0 to 100", {"harbour": "wide"}),
                           ("Marrow: goodLvl must be a whole number", {"goodLvl": True}),
                           ("Marrow: good must be a word", {"good": 4}),
                           ("Marrow: buildings must be a list of names", {"buildings": [["Market"]]}),
                           ("Marrow: buildings must be a list of names", {"buildings": {"Market": 1}})):
            self.refused(word, lambda: towns.atlas({"provinces": [{"id": "a", "name": "Marrow", **more}]}))
        self.refused("needs an id and a name", lambda: towns.atlas({"provinces": [{"id": "a"}]}))
        self.refused("with a list of provinces", lambda: towns.atlas([]))

    def test_the_free_table_sets_kinds_against_room(self):
        self.assertEqual(towns.table(towns.atlas(self.PAGE)).splitlines(), [
            "Marrow: 7 kinds of building, room for 2, 5 over", "Sedge: 0 kinds of building, room for 5",
            "Tarn: the map file's answer gives no buildings and no size",
            "1 of the 2 provinces with both figures hold more kinds than their room."])

    def test_the_sheet_says_what_is_known_asks_for_the_rest_and_guesses_nothing(self):
        marrow, _, tarn = towns.atlas(self.PAGE)["provinces"]
        text = towns.sheet(marrow)
        self.assertSays(text, "its fort: keep", "its trade good: salt", "Salt works (level 4)", "About how many people",
                        "What does it live by?", "On which side does water lie", "nothing is guessed")
        self.assertEqual(text.count("?"), len(towns.ASKED))
        bare = towns.sheet(tarn)
        self.assertEqual(bare.splitlines()[:2], ["Tarn: what is known.",
                                                 "Not known, and only the DM can say (nothing is guessed):"])
        full = towns.sheet({**marrow, **town(lives_by="salt", walls="none")})
        self.assertSays(full, "people: 300 in year 0; 5,000 in year 400", "walls: none", "water: none",
                        "Nothing more needs asking.", never=("?",))
        self.refused("needs the town's name", lambda: towns.sheet({}))

    def test_the_command_reads_a_side_file_or_the_page_s_raw_answer(self):
        path = self.tmp / "side.json"
        for given in (self.PAGE, towns.atlas(self.PAGE)):
            path.write_text(json.dumps(given), encoding="utf-8")
            code, out, _ = captured(towns.main, ["--side", str(path)])
            self.assertEqual((code, "Marrow: 7 kinds" in out), (0, True))
        self.assertIn("its trade good: salt", captured(towns.main, ["--side", str(path), "--sheet", "Marrow"])[1])
        self.assertEqual(captured(towns.main, ["--side", str(path), "--sheet", "Fell"])[::2],
                         (1, "the file has no province named Fell\n"))
        path.write_text("{", encoding="utf-8")
        self.assertEqual(captured(towns.main, ["--side", str(path)])[::2],
                         (1, "side.json: the file cannot be read; it must be one { ... } holding the numbers\n"))


class TownsBuilt(Refuses):
    def test_a_kind_rises_when_its_cause_has_held_and_only_where_it_holds(self):
        world = land.made_up()
        run = play(5)
        for p, place in enumerate(world["provinces"]):
            for kind in ("market", "granary", "temple", "walls", "harbour"):
                due = place["people"] >= towns.DEFAULTS["towns_need_" + kind] and (kind != "harbour" or place["coast"])
                self.assertEqual(at(run, p, kind), (1, 5) if due else (0, 0), (place["name"], kind))
            for kind in ("academy", "workshop", "yard"):                             # no rung is reached
                self.assertEqual(at(run, p, kind), (0, 0))
        self.assertEqual(sum(play(4).state.lists["built"]), 0)
        self.assertEqual(said(run, "market raised")[0]["causes"], ["there were people enough to trade"])
        self.assertEqual(run.faults, [])

    def test_a_rung_opens_a_craft_and_a_realm_raises_its_yard_at_its_seat_alone(self):
        run = play(5, {"rung": lambda y: [5, 3, 1, 0, 0, 0, 0, 0], "pop": lambda y: [9000, 20000, 30000] * 8})
        self.assertEqual([p for p in range(24) if at(run, p, "yard")[0]], [2])
        self.assertEqual([p for p in range(24) if at(run, p, "academy")[0]], [0, 1, 2, 3, 4, 5])
        self.assertEqual([p for p in range(24) if at(run, p, "workshop")[0]], list(range(9)))

    def test_what_stands_is_kept_on_fewer_people_and_falls_after_long_neglect_then_rises_again(self):
        folk = lambda y: [2000 if y < 10 else 1000 if y < 20 else 999 if y < 40 else 2000] * 24
        seen = {}
        run = play(50, {"pop": folk}, each=lambda y, r: seen.update({y: at(r, 0, "market")}))
        self.assertEqual([seen[y] for y in (4, 5, 19, 24, 25, 43, 44)],              # six years of neglect from year 20
                         [(0, 0), (1, 5), (1, 5), (1, 5), (2, 25), (2, 25), (1, 44)])
        self.assertEqual([(e["year"], e["line"]) for e in run.told() if e["subject"] == "Amber seat"], [
            (5, "Amber seat raised a market: there were people enough to trade."),
            (25, "The market of Amber seat was brought to ruin by long neglect."),
            (44, "Amber seat raised its market again out of the ruin: there were people enough to trade.")])

    def test_each_named_thing_ruins_what_it_should_and_nothing_rises_meanwhile(self):
        sure = {"towns_siege_odds": 1000, "towns_hunger_odds": 1000, "towns_sick_odds": 1000, "towns_fire_odds": 1000}
        base = {"pop": flat(20000), "rung": flat(3, 8)}
        hurt = lambda bad, good, size=24: lambda y: [bad if y == 10 else good] * size
        everything = {"walls", "market", "granary", "temple", "academy", "workshop"}
        for name, bad, good, size, cause, whom in (
                ("siege", 60, 59, 24, towns.SIEGE, everything), ("dry", 4, 3, 4, towns.FIRE, everything - {"walls"}),
                ("fare", 250, 251, 24, towns.HUNGER, {"market", "academy", "workshop"}),
                ("ill", 2300, 2200, 24, towns.SICK, {"market", "academy", "workshop"})):
            run = play(10, {**base, name: hurt(bad, good, size)}, sure)              # Birch seat has no coast
            self.assertEqual({k for k in towns.KINDS if at(run, 3, k) == (2, 10)}, whom, name)
            lost = [e for e in run.told() if e["year"] == 10 and e["subject"] == "Birch seat"]
            self.assertEqual({(e["kind"], *e["causes"]) for e in lost}, {(f"{k} ruined", cause) for k in whom})
            self.assertTrue(all(cause in e["line"] for e in lost))
        self.assertEqual(sum(play(9, {**base, "siege": flat(60)}, sure).state.lists["built"]), 0)
        run = play(10, {**base, "siege": hurt(60, 0)}, {"towns_siege_odds": 0})      # the walls always go
        self.assertEqual((at(run, 0, "walls"), at(run, 0, "market")), ((2, 10), (1, 5)))

    def test_only_a_yard_burns_of_the_gas(self):
        run = play(8, {"pop": flat(20000), "rung": flat(5, 8)}, {"towns_store_odds": 1000})
        self.assertEqual({(e["kind"], e["causes"][0], e["year"]) for e in run.told() if "ruined" in e["kind"]},
                         {("yard ruined", towns.STORES, 6)})

    def test_the_choices_walls_are_the_walls_and_a_chosen_thing_rises_sooner(self):
        run = play(5, {"walls": lambda y: [2] + [0] * 23, "pop": flat(20000)}, {"towns_haste": 5})
        self.assertEqual([p for p in range(24) if at(run, p, "walls")[0]], [0])
        self.assertEqual(at(run, 0, "walls"), (1, 1))
        self.assertEqual(said(run, "walls raised")[0]["causes"], [towns.CHOSE])
        wants = lambda thing: {"chosen": lambda y: [choices.THINGS.index(thing)] + [-1] * 7, "rung": flat(3, 8),
                               "pop": lambda y: [900, 901, 10] * 8}                  # too few for anything of itself
        for thing, kind in (("academy", "academy"), ("store", "granary")):
            run = play(3, wants(thing), {"towns_haste": 2})
            self.assertEqual([(e["kind"], e["subject"], e["year"]) for e in run.told()],
                             [(f"{kind} raised", "Amber fields", 3)])                # the seat: its most peopled
        self.assertEqual(play(9, wants("roads")).told(), [])

    def test_a_pin_happens_in_the_dm_s_words_and_a_drop_leaves_the_world_as_it_was(self):
        b = book()
        b.add("pin", 3, "The DM says so.", DAY, event="temple raised", subject="Dune edge", line="A shrine rose.")
        b.add("pin", 8, "The DM says so.", DAY, event="market ruined", subject="Amber seat",
              line="The market burned on the night of the feast.")
        b.add("drop", 1, "No walls there.", DAY, event="walls raised", subject="Amber fields", until=9)
        run = play(12, rulings=b)
        self.assertEqual(at(run, 11, "temple"), (1, 3))
        self.assertEqual([(e["line"], e["causes"], e["rank"]) for e in said(run, "market ruined")],
                         [("The market burned on the night of the feast.", [towns.PIN], 1)])
        self.assertEqual([e["year"] for e in said(run, "walls raised", "Amber fields")], [10])
        self.assertEqual(at(play(9, rulings=b), 1, "walls"), (0, 0))
        self.assertEqual((run.faults, [n for y in sorted(run.notes) for n in run.notes[y]]), ([], []))

    def test_a_pin_that_cannot_happen_goes_unanswered_with_a_note(self):
        b = book()
        for event, subject in (("harbour raised", "Birch seat"), ("market ruined", "Amber seat"),
                               ("temple mended", "Amber seat")):                     # no coast; nothing stands; no ruin
            b.add("pin", 3, "So ruled.", DAY, event=event, subject=subject, line="It was so.")
        run = play(3, rulings=b)
        self.assertEqual((sum(run.state.lists["built"]), len(run.notes[3]), run.faults), (0, 3, []))
        b.add("pin", 6, "So ruled.", DAY, event="market raised", subject="Amber seat", line="It rose twice.")
        self.assertEqual(len(play(6, rulings=b).notes[6]), 1)                        # it has stood since year five

    def test_a_change_kept_as_it_was_offered_changes_nothing_else(self):
        given = {"pop": lambda y: [20000 if y < 9 or y > 18 else 900] * 24}
        run = play(30, given)
        for what in ("raised", "ruined", "mended"):
            e = said(run, f"market {what}", "Birch seat")[0]
            b = book()
            b.add("keep", e["year"], "Yes.", DAY, event=e["kind"], subject=e["subject"], line=e["line"])
            self.assertEqual(play(30, given, rulings=b).chain[30], run.chain[30], what)

    def test_people_are_the_granary_s_else_the_first_realm_s_else_as_they_began(self):
        world = land.made_up()
        began = [p["people"] for p in world["provinces"]]
        self.assertEqual(towns.folk(world, None), began)
        doubled = {**world, "reads": ("people",)}
        self.assertEqual(towns.folk(doubled, lambda name: [2 * v for v in world["people"]]), [2 * v for v in began])
        self.assertEqual(towns.folk({**world, "reads": ("people", "pop")}, {"pop": [4], "people": [9]}.get), [4])

    def test_the_same_twice_in_any_process(self):
        code = ("import sys; from worldengine import towns; w = towns.made_up(); "
                "print(towns.worked(w, 150, int(sys.argv[1]), towns.numbers()).chain[150])")
        here = towns.worked(towns.made_up(), 150, 7, towns.numbers()).chain[150]
        self.assertEqual({fresh_python(self, code, "7", seed) for seed in (1, 2)}, {here})
        self.assertNotEqual(towns.worked(towns.made_up(), 150, 8, towns.numbers()).chain[150], here)

    def test_three_hundred_hard_years_under_the_checker_and_a_planted_fault_is_caught(self):
        hard = {"pop": lambda y: [3000 + 900 * (y // 40 % 9)] * 24, "rung": lambda y: [min(5, y // 40)] * 8,
                "siege": lambda y: [90 * ((y + p) % 37 == 0) for p in range(24)], "dry": lambda y: [y % 6] * 4,
                "fare": lambda y: [100 + 100 * (y % 9)] * 24, "ill": lambda y: [500 * (y % 50 == 0)] * 24}
        run = play(300, hard)
        self.assertEqual(run.faults, [])
        self.assertGreater(len({e["causes"][0] for e in run.told()}), 10)            # the test bites
        for e in run.told():
            self.assertFalse(any(ch.isdigit() for ch in e["line"]), e["line"])
            self.assertNotEqual(e["causes"], [events.BY_CHANCE])
            self.assertIn(e["causes"][0], e["line"])
        after = run.state.copy()
        after.lists["built"][4] = 3
        before = State(299, run.state.copy().lists)
        self.assertIn("built[4] is 3", turn.judge(before, after, [], bounds=towns.bounds(land.made_up()))[0])

    def test_a_whole_age_does_not_flood_the_chronicle(self):
        run = towns.worked(towns.made_up(), 1600, 7, towns.numbers())
        told = [e for e in run.told() if e["kind"] in towns.SAYS]
        self.assertEqual(run.faults, [])
        self.assertLess(sum(e["rank"] < 3 for e in told), 200)
        self.assertEqual({e["kind"].split()[0] for e in told}, set(towns.KINDS))


class TownsPlan(Refuses):
    def test_the_plan_of_a_year_is_contained_in_the_plan_of_every_later_year(self):
        lots = [[90, "market", "raised", "x"], [120, "yard", "raised", "x"], [150, "market", "ruined", "a fire"],
                [170, "harbour", "raised", "x"], [260, "market", "mended", "x"]]
        for facts in (town(), town(water="east"), town(water="south-west", works=lots),
                      town(people=[[0, 4000], [100, 90000], [200, 50], [900, 200000]], works=lots)):   # and a fall
            for seed in (1, 2, 3):
                last = fixed(towns.plan(seed, facts, 900))
                for year in range(0, 900, 60):
                    now = fixed(towns.plan(seed, facts, year))
                    self.assertEqual(now, last[:len(now)], (seed, year))
                    self.assertTrue(all(q[2] <= year for q in now))
                self.assertEqual(len({q[4:] for q in last}), len(last))              # no two on one ground
                self.assertEqual(len({q[0] for q in last}), len(last))

    def test_the_ground_grows_with_the_people_and_stops_when_they_do(self):
        size = lambda year: sum(q["hectares"] for q in towns.plan(5, town(), year))
        self.assertEqual(len(towns.plan(5, town(), 0)), 1)                           # three hundred fit the middle
        self.assertTrue(42 <= size(400) < 42 + 6)                                    # five thousand: forty-two hectares
        self.assertEqual(size(400), size(2000))
        great = sum(q["hectares"] for q in towns.plan(5, town(people=[[0, 1000000]]), 0))
        self.assertTrue(2235 <= great < 2235 + 40)                                   # the note's own table
        self.assertEqual(towns.plan(5, town(founded=0), -1), [])

    def test_the_whole_root_and_the_people_between_counts(self):
        for v in (*range(200), 10 ** 21 - 1, 10 ** 21, 999999999 ** 2, 999999999 ** 2 - 1):
            self.assertEqual(towns.root(v), math.isqrt(v))
        counts = [[100, 1000], [200, 500]]
        self.assertEqual([towns.living(0, counts, 300, y) for y in (0, 50, 100, 150, 200, 900)],
                         [300, 650, 1000, 750, 500, 500])
        self.assertEqual(towns.living(0, [[100, 80]], 300, 0), 80)                   # and no more founded it

    def test_the_harbour_quarter_alone_takes_the_water_s_side(self):
        got = towns.plan(3, town(water="east", people=[[0, 60000]]), 0)
        self.assertEqual([(q["kind"], q["ring"]) for q in got if q["bearing"] == "east"], [("harbour", 1)])
        self.assertGreater(max(q["ring"] for q in got), 3)
        self.assertNotIn("harbour", [q["kind"] for q in towns.plan(3, town(people=[[0, 60000]]), 0)])

    def test_with_the_turn_s_works_a_quarter_rises_with_its_building_and_stands_as_it_does(self):
        lots = [[40, "walls", "raised", "x"], [50, "temple", "raised", "x"], [70, "temple", "ruined", "a long siege"],
                [130, "temple", "mended", "x"], [140, "yard", "raised", "x"]]
        facts = town(works=lots)
        temple = lambda year: next((q for q in towns.plan(4, facts, year) if q["kind"] == "temple"), None)
        self.assertIsNone(temple(49))
        self.assertEqual([(temple(y)["condition"], temple(y)["since"], temple(y)["cause"]) for y in (50, 70, 129, 130)],
                         [("whole", 50, ""), ("in ruin", 70, "a long siege"), ("in ruin", 70, "a long siege"),
                          ("raised again", 130, "x")])
        self.assertEqual({q["kind"] for q in towns.plan(4, facts, 400)}, {"old middle", "dwellings", "temple", "yard"})
        self.assertEqual({q["condition"] for q in towns.plan(4, facts, 100) if q["kind"] != "temple"}, {"whole"})
        yard = [q for q in towns.plan(4, facts, 140) if q["kind"] == "yard"][0]
        self.assertGreaterEqual(yard["ring"], 2 + max(q["ring"] for q in towns.plan(4, facts, 139)))
        self.assertEqual([temple(y)["level"] for y in (69, 129, 189, 190, 999)], [1, 1, 1, 2, 5])

    def test_the_walls_go_round_what_stood_and_do_not_move(self):
        facts = town(people=[[0, 5000], [300, 60000]], works=[[10, "walls", "raised", "x"],
                                                              [200, "walls", "ruined", "a long siege"]])
        self.assertIsNone(towns.circuit(4, facts, 9))
        year, ring, how, since, why = towns.circuit(4, facts, 250)
        self.assertEqual((year, how, since, why), (10, "in ruin", 200, "a long siege"))
        self.assertEqual(ring, max(q["ring"] for q in towns.plan(4, facts, 10)))
        self.assertLess(ring, max(q["ring"] for q in towns.plan(4, facts, 250)))
        self.assertEqual(towns.circuit(4, town(walls=30), 40)[:3], (30, 1, "whole"))
        self.assertIsNone(towns.circuit(4, town(walls="none"), 40))

    def test_the_seed_and_the_name_make_the_plan(self):
        facts = town(people=[[0, 40000]])
        self.assertEqual(towns.plan(9, facts, 50), towns.plan(9, dict(facts), 50))
        self.assertNotEqual(fixed(towns.plan(9, facts, 50)), fixed(towns.plan(10, facts, 50)))
        self.assertNotEqual(fixed(towns.plan(9, facts, 50)), fixed(towns.plan(9, {**facts, "name": "Sedge"}, 50)))

    def test_a_fact_it_needs_is_asked_for_and_a_bad_one_refused(self):
        for key in ("people", "founded", "water"):
            self.refused(f"Marrow: its plan cannot be worked without {key}.",
                         lambda: towns.plan(1, town(**{key: None}), 5))
        for word, more in (("people is a list", {"people": 5000}), ("people is a list", {"people": [[5, 1], [5, 2]]}),
                           ("people is a list", {"people": [[0, 10 ** 8]]}), ("founded must be", {"founded": 1}),
                           ("water is none, or one of north", {"water": "left"}), ("walls is none", {"walls": -4})):
            self.refused(word, lambda: towns.plan(1, town(**more), 5))
        self.refused("needs the town's name", lambda: towns.plan(1, town(name=" "), 5))


class TownsPage(Refuses):
    WORKS = [[40, "walls", "raised", "the realm chose it"], [50, "market", "raised", "people enough to trade"],
             [70, "market", "ruined", "a fire in a dry storm"]]

    def test_what_lies_beside_what(self):
        q = lambda ring, bearing: {"ring": ring, "bearing": bearing}
        for a, b, want in ((q(0, "the middle"), q(1, "south"), True), (q(0, "the middle"), q(2, "south"), False),
                           (q(1, "north"), q(1, "north-west"), True), (q(1, "north"), q(1, "east"), False),
                           (q(2, "north"), q(3, "north"), True), (q(2, "north"), q(3, "north-east"), False),
                           (q(2, "north"), q(2, "north"), False), (q(0, "the middle"), q(0, "the middle"), False)):
            self.assertEqual((towns.beside(a, b), towns.beside(b, a)), (want, want), (a, b))

    def test_minutes_on_foot_by_hand(self):
        n = towns.numbers(over={"towns_core": 22, "towns_pace": 100, "towns_winding": 1000})
        middle, near, far = ({"ring": r, "bearing": b} for r, b in ((0, "the middle"), (1, "east"), (3, "west")))
        # a ring is the root of 70,000, 264 metres, deep: ring one's middle is 396 metres out, ring three's 924
        self.assertEqual([towns.minutes(middle, near, n), towns.minutes(near, far, n), towns.minutes(far, near, n)],
                         [3, 13, 13])
        self.assertEqual(towns.minutes(near, near, n), 1)

    def test_the_page_tells_the_town_and_says_it_is_invented(self):
        facts = town(works=self.WORKS, water="north", lives_by="salt")
        text = towns.page(3, facts, 80)
        lines, got = text.splitlines(), towns.plan(3, facts, 80)
        self.assertSays(text, "Marrow, year 80. " + towns.INVENTED, "About 1,240 people", "Water lies to the north.",
                        "It lives by salt.", "Its walls were raised in year 40 and are whole.",
                        "is in ruin since year 70 (a fire in a dry storm)", "It lies beside the old middle",
                        f"From the old middle to the market quarter is about "
                        f"{towns.minutes(*[q for q in got if q['kind'] != 'dwellings'], towns.numbers())} minute",
                        "In year 70 its market was brought to ruin: a fire in a dry storm.")
        self.assertEqual(sum("was founded in" in line for line in lines), len(got))
        self.assertNotIn("in ruin", towns.page(3, facts, 69))                        # nothing of a later year is told
        self.assertSays(towns.page(3, town(), 5), "Nothing is known of its walls.", "No water lies beside it.")
        self.assertIn("It has no walls.", towns.page(3, town(walls="none"), 5))
        self.assertEqual(towns.page(3, town(), -5),
                         "Marrow, the year 5 before the count begins. It is not yet founded.")

    def test_every_quarter_of_the_flat_plan_is_a_named_shape_and_colour_is_never_the_only_sign(self):
        facts = town(name="Marrow & <Sons>", works=self.WORKS, water="north", people=[[0, 30000]])
        got, text = towns.plan(3, facts, 80), towns.draw(3, facts, 80)
        svg, ns = ET.fromstring(text), "{http://www.w3.org/2000/svg}"
        self.assertSays(svg.get("aria-label"), "Plan of Marrow & <Sons>, year 80", "invented by rule")
        shapes = svg.findall(f"{ns}g")
        self.assertEqual(len(shapes), len(got) + 1)                                  # and the walls
        words = [t.text for t in svg.findall(f"{ns}text")]
        for i, (shape, q) in enumerate(zip(shapes, got), 1):
            name = shape.get("aria-label")
            self.assertTrue(name.startswith(q["name"] + ", "))
            self.assertEqual((shape.get("role"), shape.find(f"{ns}title").text, shape.find(f"{ns}text").text),
                             ("img", name, str(i)))
            self.assertIn(f"{i}. {name}", words)                                     # the number's key, in words
            self.assertEqual("ruin" in shape.find(f"{ns}polygon").get("class"), "in ruin" in name)
        self.assertEqual(shapes[-1].get("aria-label"), "the walls, whole")
        self.assertIn("Water lies to the north", words)
        _x, _y, wide, tall = (int(v) for v in svg.get("viewBox").split())
        for p in svg.iter(f"{ns}polygon"):
            for spot in p.get("points").split():
                x, y = (int(v) for v in spot.split(","))
                self.assertTrue(0 < x < 700 and 40 < y < tall and wide > 700, spot)
        self.refused("not yet founded", lambda: towns.draw(3, town(), -5))

    def test_the_command_runs_the_made_up_world_and_writes_a_plan_under_out(self):
        with mock.patch.object(towns, "ROOT", self.tmp):
            code, out, err = captured(towns.main, ["--years", "120", "--town", "Dune seat", "--year", "100"])
            self.assertEqual((code, err), (0, ""))
            plan = self.tmp / "out" / "world-towns" / "dune-seat-100.svg"
            self.assertSays(out, "The town of Dune seat, year 100.", towns.INVENTED, str(plan))
            ET.fromstring(plan.read_text(encoding="utf-8"))
            code, out, _ = captured(towns.main, ["--years", "120"])
        self.assertEqual(code, 0)
        self.assertSays(out, "no model is called", "world_towns is on", "market: ", "found 0 faults", "Chain ")

    def test_a_town_of_a_run_has_the_run_s_works_and_a_past_and_water_only_on_a_coast(self):
        world, n = towns.made_up(), towns.numbers()
        run = towns.worked(world, 200, 7, n)
        coast, inland = towns.of_run(world, run, "Amber seat", n), towns.of_run(world, run, "Birch seat", n)
        self.assertIn(coast["water"], towns.BEARINGS)
        self.assertEqual((inland["water"], coast["founded"]), ("none", -200))
        self.assertEqual(coast["people"][0], [0, 14000 * 300 // 1000 * 120 // 1000])
        self.assertEqual({w[1] for w in coast["works"]} - set(towns.KINDS), set())
        self.assertEqual(len(coast["works"]), sum(e["subject"] == "Amber seat" for e in run.told()))
        kinds = {q["kind"] for q in towns.plan(7, coast, 200, n)}
        self.assertEqual(kinds, {"old middle", "dwellings"} | {w[1] for w in coast["works"] if w[1] != "walls"})

    def test_a_mistake_in_the_command_is_one_plain_line(self):
        for given, word in ((["--years", "x"], "--years must be given one value"), (["--year", "9000"], "--years runs"),
                            (["--years", "3", "--town", "Fell"], "there is no province named Fell"),
                            (["--fly"], "no such flag")):
            code, out, err = captured(towns.main, given)
            self.assertEqual((code, out, err.count("\n")), (1, "", 1), given)
            self.assertIn(word, err)


if __name__ == "__main__":
    unittest.main()
