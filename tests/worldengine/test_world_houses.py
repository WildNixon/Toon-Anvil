"""Houses and seats: the
register and its refusals, the clock of generations, houses in the yearly turn and the three ways a seat passes.
Every world here is made up in the test: no map is read, no model is asked, and nothing is written
outside a scratch folder."""
import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from .helpers import ROOT, captured, refusal, REPO
from .test_living_hexes import clean
from .test_world_turn import book, ships_on, told

from worldengine import chance, events, houses, turn
from worldengine.state import State

N = dict(houses.DEFAULTS)
BARREN = {"heirs_none": 1000, "heirs_one": 0, "heirs_two": 0, "fall": 0}       # no head ever has an heir
MADE = "2026-12-23"


def house(name, realm=0, founded=0, span=70, **more):
    return {"name": name, "realm": realm, "founded": founded, "span": span, **more}


def seat(name, realm, way, holder=""):
    return {"name": name, "realm": realm, "way": way, "holder": holder}


def world():
    return {"realms": ["Amber", "Birch"],
            "houses": [house("Alder"), house("Bryn", founded=40, parent="Alder"), house("Corr"),
                       house("Dace", 1, span=110), house("Elm", 1, span=45), house("Fenn", 1, span=400, held=True)],
            "seats": [seat("the crown", 0, "blood", "Alder"), seat("the chair", 1, "choice", "Dace"),
                      seat("the old throne", 1, "standing", "Fenn")]}


def run(w=None, years=0, seed=7, law=None, over=None, more=None, shared=None):
    w = w or world()
    r = turn.Run(State(0, {**houses.lists(w), **(more or {})}), houses.steps(w, shared), seed, {**N, **(over or {})},
                 check=lambda a, b, out, rules: turn.judge(a, b, out, rules, bounds=houses.bounds(w)))
    r.to(years, law)
    return r


def row(w, name):
    return next(h for h in houses.cast(w)[1] if h["name"] == name)


class HousesRegister(unittest.TestCase):
    def test_the_file_holds_no_decimal_no_clock_no_chance_of_its_own_and_imports_little(self):
        path = ROOT / "houses.py"
        self.assertEqual(clean(path), [])
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        got = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        got |= {n.module or "." for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertLessEqual(got, {"argparse", "json", "sys", "pathlib", "__future__", ".", "state"})
        self.assertLessEqual(max(map(len, text.splitlines())), 120)
        self.assertLessEqual(len(text.splitlines()), 450)
        for block in ("H4", "H5", "H6", "H7", "H8"):
            self.assertIn(block, houses.__doc__)

    def test_the_numbers_as_shipped_are_the_defaults_and_the_note_names_each(self):
        self.assertEqual(houses.numbers(), N)
        note = json.loads((ROOT / houses.FILE).read_text(encoding="utf-8"))["note"]
        self.assertIn("PROVISIONAL", note)
        for key in N:
            self.assertIn(key, note)
        self.assertEqual(sorted(houses.LIMITS), sorted(N))

    def test_a_bad_numbers_file_is_refused_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.assertEqual(houses.numbers(tmp), N)                             # no file: the defaults
            (tmp / "config").mkdir()
            path = tmp / houses.FILE
            path.write_text('{"note": "words", "term": 12}', encoding="utf-8")
            self.assertEqual(houses.numbers(tmp), {**N, "term": 12})
            self.assertEqual(houses.numbers(tmp, over={"term": 9, "luck": 0}), {**N, "term": 9, "luck": 0})
            for text, word in (("{", "the file cannot be read"), ("[]", "must be one { ... }"),
                               ('{"fall": 1, "fall": 2}', "fall is written twice"),
                               ('{"bent": 1}', "bent is not a number this file has"),
                               ('{"jitter": 50}', "jitter must be a whole number from 0 to 49"),
                               ('{"term": 1.5}', "term must be a whole number from 1 to 1000"),
                               ('{"young": true}', "young must be a whole number"),
                               ('{"fall": "often"}', "fall must be a whole number"),
                               ('{"gen_least": 200}', "gen_least is above gen_most"),
                               ('{"heirs_none": 900}', "heirs_none, heirs_one and heirs_two")):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError) as e:
                    houses.numbers(tmp)
                self.assertTrue(str(e.exception).startswith("world_houses.json: "), text)
                self.assertIn(word, str(e.exception))
                self.assertNotIn("\n", str(e.exception))
            path.write_text("{}", encoding="utf-8")
            refusal(self, ValueError, lambda: houses.numbers(tmp, over={"luck": -1}), "world_houses.json: luck must be")

    def test_a_bad_world_is_refused_by_name(self):
        def change(what, at, **parts):
            w = world()
            w[what][at] = {**w[what][at], **parts}
            return w
        cases = [("not a world", "three lists"), ({"realms": ["Amber"], "houses": []}, "three lists"),
                 ({**world(), "realms": []}, "realms must be"), ({**world(), "realms": ["Amber", "amber"]}, "realms"),
                 ({**world(), "realms": ["Amber", "Birch2"]}, "no digit"),
                 ({**world(), "houses": ["Alder"]}, "house 1 must be one { ... }"),
                 (change("houses", 0, bent="keeps"), "house 1: bent is not a thing a house has"),
                 (change("houses", 0, name="Al:der"), "house 1: name"), (change("houses", 0, name=" Alder"), "name"),
                 (change("houses", 0, name="Alder the 2nd"), "house 1: name"),
                 (change("houses", 0, realm=2), "house 1: realm"), (change("houses", 0, realm=True), "house 1: realm"),
                 (change("houses", 0, founded=-1), "house 1: founded"), (change("houses", 0, span=0), "house 1: span"),
                 (change("houses", 0, span=70.5), "house 1: span"),
                 (change("houses", 2, name="ALDER"), "house 3: house:amber:alder is there twice"),
                 (change("houses", 1, parent="Nobody"), "house 2: parent"),
                 (change("houses", 1, parent="Dace"), "house 2: parent"),
                 (change("houses", 1, founded=0, parent="Corr"), "house 2: parent"),      # Corr is written below it
                 (change("houses", 0, founded=50), "house 2: parent"),          # the parent would be the younger
                 (change("houses", 1, founder=40), "house 2: founder"), (change("houses", 0, held="yes"), "held"),
                 (change("seats", 0, way="vote"), "seat 1: way must be one of blood, choice, standing"),
                 (change("seats", 0, holder="Dace"), "seat 1: holder"), (change("seats", 0, holder="Bryn"), "holder"),
                 (change("seats", 0, holder=None), "seat 1: holder"), (change("seats", 0, term=3), "seat 1: term"),
                 (change("seats", 2, name="The Chair"), "seat 3: seat:birch:the chair is there twice"),
                 (change("seats", 1, realm=-1), "seat 2: realm")]
        for bad, word in cases:
            for ask in (houses.cast, houses.lists, houses.steps, houses.listing):
                with self.assertRaises(ValueError) as e:
                    ask(bad)
                self.assertTrue(str(e.exception).startswith("the world of houses: "), word)
                self.assertIn(word, str(e.exception))
        w = {**world(), "another module's part": 5}                             # other parts of the world are let be
        self.assertEqual(houses.lists(w), houses.lists(world()))

    def test_the_lists_at_year_nought_and_the_keys(self):
        got = houses.lists(world())
        self.assertTrue(all(name.startswith(("house_", "seat_")) for name in got))
        self.assertEqual(got["house_stage"], [1, 0, 1, 1, 1, 1])                  # Bryn has not yet risen
        self.assertEqual(got["seat_holder"], [0, 3, 5])
        self.assertEqual((sum(got["seat_terms"]), got["seat_terms"][0], got["seat_terms"][6 + 3]), (3, 1, 1))
        empty = {**world(), "seats": [seat("the crown", 0, "choice")]}
        self.assertEqual(houses.lists(empty)["seat_holder"], [-1])
        _, cast, seats = houses.cast(world())
        self.assertEqual([h["key"] for h in cast][:2], ["house:amber:alder", "house:amber:bryn"])
        self.assertEqual((cast[1]["parent"], cast[0]["parent"], seats[1]["key"]), (0, -1, "seat:birch:the chair"))
        State(0, got)                                                            # whole numbers a state will hold

    def test_the_listing_is_the_same_twice_and_offers_each_later_house_as_a_pin(self):
        lines = houses.listing(world())
        self.assertEqual(lines, houses.listing(world()))
        text = "\n".join(lines)
        self.assertIn("house:amber:bryn: House Bryn, from year 40, a generation of 24 years, a younger line of House "
                      "Alder (candidate pin: house rises, year 40)", text)
        self.assertIn("house:birch:fenn: House Fenn, from year 0, a generation of 140 years, held", text)
        self.assertIn("seat:birch:the chair: the chair, passes by choice, held by House Dace", text)
        self.assertIn("the old throne, never passes unless pinned", text)
        self.assertEqual(len(lines), 2 + 6 + 3)

    def test_the_switch_ships_on_and_only_a_true_true_is_on(self):
        self.assertEqual((houses.SWITCH, houses.FILE), ("world_houses", "config/world_houses.json"))
        ships_on(self, houses.on, "world_houses")


class HousesClock(unittest.TestCase):
    def test_a_generation_by_hand(self):
        for span, want in ((45, 18), (60, 21), (70, 24), (100, 35), (150, 52), (400, 140), (600, 150), (10, 18)):
            self.assertEqual(houses.gen(span, N), want, span)
        self.assertEqual(houses.gen(70, {**N, "gen_share": 50, "gen_most": 30}), 30)

    def test_each_head_ends_near_its_place_on_the_calendar_and_after_the_one_before(self):
        w = world()
        for name, founded in (("Alder", 0), ("Bryn", 40), ("Dace", 0), ("Elm", 0), ("Fenn", 0)):
            h = row(w, name)
            g = houses.gen(h["span"], N)
            ends = [houses.ends(7, h, b, N) for b in range(80)]
            for b, end in enumerate(ends):
                self.assertLessEqual(abs(end - (founded + (b + 1) * g)), g // 4, (name, b))
                grown = houses.grown(7, h, b, N)
                if b:
                    self.assertGreater(end, ends[b - 1])
                    self.assertTrue(ends[b - 1] - g <= grown - h["span"] // 5 <= ends[b - 1], (name, b))
                else:
                    self.assertEqual(grown, founded)
            self.assertGreater(len(set(e - (founded + (b + 1) * g) for b, e in enumerate(ends))), 3)   # it does vary

    def test_the_years_come_from_the_seed_and_the_key_alone(self):
        w = world()
        alder = row(w, "Alder")
        years = [houses.ends(7, alder, b, N) for b in range(30)]
        self.assertNotEqual(years, [houses.ends(8, alder, b, N) for b in range(30)])
        self.assertNotEqual([y % 24 for y in years], [houses.ends(7, row(w, "Corr"), b, N) % 24 for b in range(30)])
        code = ("import tests.worldengine.test_world_houses as t; from worldengine import houses as h;"
                " a = t.row(t.world(), 'Alder'); print([(h.ends(7, a, b, t.N), h.grown(7, a, b, t.N), "
                "h.heirs(7, a, b, t.N)) for b in range(30)])")
        got = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, check=True,
                             env={"PYTHONHASHSEED": "31", "SYSTEMROOT": "C:\\Windows"}).stdout.strip()
        self.assertEqual(got, str([(y, houses.grown(7, alder, b, N), houses.heirs(7, alder, b, N))
                                   for b, y in enumerate(years)]))

    def test_moving_a_founding_year_moves_that_house_and_no_other(self):
        w, moved = world(), world()
        moved["houses"][2]["founded"] = 13
        for name, shift in (("Corr", 13), ("Alder", 0), ("Dace", 0)):
            a, b = row(w, name), row(moved, name)
            self.assertEqual([houses.ends(7, b, n, N) - houses.ends(7, a, n, N) for n in range(40)], [shift] * 40)

    def test_who_holds_a_house_in_a_year(self):
        w = world()
        for name, about in (("Elm", 88), ("Alder", 66), ("Dace", 42), ("Fenn", 11)):          # the note's own table
            h = row(w, name)
            heads = houses.holds(7, h, 1600, N) + 1
            self.assertLessEqual(abs(heads - about), 2, name)
            for year in (0, 1, 77, 400, 1599):
                band = houses.holds(7, h, year, N)
                self.assertGreater(houses.ends(7, h, band, N), year)
                self.assertTrue(band == 0 or houses.ends(7, h, band - 1, N) <= year)
        alder = row(w, "Alder")
        end = houses.ends(7, alder, 3, N)
        self.assertEqual(houses.holds(7, alder, end - 10, N), 3)
        self.assertEqual(houses.holds(7, alder, end - 10, N, above=3), 4)      # head 3 cut short: 4 takes over early
        self.assertEqual(houses.holds(7, alder, end, N, above=3), 4)           # and no later band is renumbered
        self.assertEqual(houses.holds(7, alder, 1000, N, above=3), houses.holds(7, alder, 1000, N))

    def test_a_founder_s_end_is_the_dm_s_where_the_world_states_it(self):
        w = world()
        w["houses"][0]["founder"] = 230
        alder = row(w, "Alder")
        self.assertEqual(houses.ends(7, alder, 0, N), 230)
        self.assertEqual((houses.holds(7, alder, 229, N), houses.holds(7, alder, 5, N)), (0, 0))
        after = houses.holds(7, alder, 230, N)
        self.assertEqual(after, houses.holds(7, row(world(), "Alder"), 230, N))    # the band the calendar gives
        self.assertEqual(houses.ends(7, alder, after, N), houses.ends(7, row(world(), "Alder"), after, N))

    def test_heirs_fall_about_as_the_numbers_say(self):
        alder = row(world(), "Alder")
        got = [houses.heirs(7, alder, b, N) for b in range(4000)]
        self.assertEqual(set(got), {0, 1, 2, 3})
        for count, share in enumerate((80, 300, 350, 270)):
            self.assertLessEqual(abs(got.count(count) - 4 * share), 120, count)
        self.assertEqual({houses.heirs(7, alder, b, {**N, **BARREN}) for b in range(50)}, {0})


class HousesTurn(unittest.TestCase):
    def test_the_same_twice_and_another_seed_gives_another_history(self):
        a, b, other = run(years=300), run(years=300), run(years=300, seed=8)
        self.assertEqual(a.chain, b.chain)
        self.assertEqual(a.told(), b.told())
        self.assertNotEqual(a.chain[300], other.chain[300])

    def test_six_hundred_years_under_the_yearly_checker(self):
        r = run(years=600, over={"fall": 100})
        self.assertEqual(r.faults, [])
        kinds = {e["kind"] for e in r.told()}
        self.assertLessEqual({"house rises", "head ends", "head falls", "house in trust", "seat passes"}, kinds)
        for e in r.told():
            self.assertFalse(any(ch.isdigit() for ch in e["line"]), e["line"])
            self.assertFalse(e["fit"])                                           # none is fit for a writer's call
            self.assertTrue(e["subject"].startswith(("house:", "head:", "seat:")))
        self.assertEqual(len({events.name(e) for e in r.told()}), len(r.told()))   # no two events share a name
        ended = [h for h, stage in enumerate(r.state.lists["house_stage"]) if stage == houses.ENDED]
        self.assertEqual(sorted(e["subject"] for e in told(r, "house ends")),
                         sorted(houses.cast(world())[1][h]["key"] for h in ended))

    def test_a_head_ends_in_the_year_of_its_key_and_the_next_takes_the_house(self):
        r, alder = run(years=200, over={"fall": 0}), row(world(), "Alder")
        got = [(e["subject"], e["year"]) for e in told(r, "head ends") if "amber:alder" in e["subject"]]
        self.assertEqual(got, [(f"head:house:amber:alder:{b}", houses.ends(7, alder, b, N)) for b in range(len(got))])
        self.assertEqual(r.state.lists["house_band"][0], len(got))
        self.assertGreaterEqual(len(got), 7)

    def test_a_later_house_rises_in_its_year_as_an_offer_and_a_drop_holds_it_back(self):
        plain = run(years=60)
        self.assertEqual([(e["subject"], e["year"]) for e in told(plain, "house rises")], [("house:amber:bryn", 40)])
        law = book()
        law.add("drop", 40, "Not so soon.", MADE, event="house rises", subject="house:amber:bryn", until=49)
        ruled = run()
        self.assertEqual(ruled.to(49, law).lists["house_stage"][1], houses.UNBORN)
        self.assertEqual(ruled.to(60, law).lists["house_stage"][1], houses.STANDS)
        self.assertEqual([e["year"] for e in told(ruled, "house rises")], [50])
        self.assertEqual(ruled.faults, [])
        bryn = row(world(), "Bryn")
        self.assertEqual(ruled.to(50, law).lists["house_band"][1], houses.holds(7, bryn, 50, N))   # its own calendar

    def test_a_drop_stops_a_head_s_end_and_the_house_is_left_as_it_was(self):
        plain = run(years=80, over={"fall": 0})
        first = told(plain, "head ends", "head:house:amber:corr:0")[0]
        year = first["year"]
        law = book()
        law.add("drop", year, "Not this year.", MADE, event="head ends", subject=first["subject"])
        ruled = run(over={"fall": 0})
        before = {name: list(ruled.to(year - 1, law).lists[name]) for name in houses.HOUSE_LISTS[:3]}
        after = ruled.to(year, law).lists
        for name in houses.HOUSE_LISTS[:3]:
            self.assertEqual(after[name][2], before[name][2], name)
        self.assertEqual(plain.to(year).lists["house_band"][2], 1)
        self.assertEqual(ruled.chain[year - 1], plain.chain[year - 1])
        self.assertNotEqual(ruled.chain[year], plain.chain[year])
        ruled.to(80, law)
        self.assertEqual([e["year"] for e in told(ruled, "head ends", first["subject"])], [year + 1])   # offered again
        self.assertEqual(ruled.faults, [])

    def test_a_house_thins_then_ends_and_a_drop_keeps_it_going_through_a_cousin(self):
        plain = run(years=400, over=BARREN)
        over = {e["subject"]: e for e in told(plain, "house ends")}
        self.assertEqual(sorted(over), ["house:amber:alder", "house:amber:bryn", "house:amber:corr",
                                        "house:birch:dace", "house:birch:elm"])      # Fenn is held: never offered
        corr = over["house:amber:corr"]
        thins = [e["year"] for e in told(plain, "house thins", "house:amber:corr")]
        self.assertEqual((len(thins), corr["causes"], corr["rank"]), (1, ["no heir of the house"], 1))
        self.assertLess(thins[0], corr["year"])                                  # one heirless head thins; two end it
        self.assertGreater(over["house:amber:alder"]["year"], over["house:amber:bryn"]["year"])   # a younger line lived
        self.assertEqual(plain.state.lists["house_stage"], [3, 3, 3, 3, 3, houses.THIN])
        self.assertEqual(plain.state.lists["house_strength"][:5], [0] * 5)
        law = book()
        law.add("drop", corr["year"], "The line goes on.", MADE, event="house ends", subject=corr["subject"], until=400)
        ruled = run(years=400, over=BARREN, law=law)
        self.assertEqual(told(ruled, "house ends", corr["subject"]), [])
        self.assertEqual(ruled.state.lists["house_stage"][2], houses.THIN)
        self.assertIn(corr["year"], [e["year"] for e in told(ruled, "house thins", corr["subject"])])
        self.assertGreater(ruled.state.lists["house_band"][2], plain.state.lists["house_band"][2])
        self.assertEqual(ruled.chain[corr["year"] - 1], plain.chain[corr["year"] - 1])
        self.assertEqual(ruled.faults, [])

    def test_a_keep_holds_an_early_end_in_place_when_an_earlier_ruling_shifts_the_rest(self):
        plain = run(years=150, over={"fall": 300})
        falls = told(plain, "head falls")
        self.assertGreater(len(falls), 8)
        kept = next(e for e in falls if e["subject"].startswith("head:house:birch:dace"))   # the first of its house
        law = book()
        law.add("keep", kept["year"], "This one is kept.", MADE, event="head falls", subject=kept["subject"],
                line=kept["line"])
        law.add("number", 1, "Heads fall less often.", MADE, name="fall", value=0)
        ruled = run(years=150, over={"fall": 300}, law=law)
        self.assertEqual([(events.name(e), e["causes"], e["rank"]) for e in told(ruled, "head falls")],
                         [(events.name(kept), ["the DM's pin"], 1)])
        self.assertEqual(ruled.to(kept["year"], law).lists["house_band"][3],
                         plain.to(kept["year"]).lists["house_band"][3])
        self.assertEqual(ruled.faults, [])

    def test_a_head_s_years_do_not_change_when_an_earlier_ruling_shifts_other_events(self):
        w, plain = world(), run(years=300, over={"fall": 300})
        first = told(plain, "head falls")[0]
        name = first["subject"].split(":")[3]
        law = book()
        law.add("drop", first["year"], "This head lives.", MADE, event="head falls", subject=first["subject"])
        ruled = run(years=300, over={"fall": 300}, law=law)
        self.assertNotEqual(ruled.chain[first["year"]], plain.chain[first["year"]])
        ends = lambda r, mine: sorted((e["subject"], e["year"]) for e in told(r, "head ends")
                                      if (e["subject"].split(":")[3] == name) == mine)
        self.assertEqual(ends(ruled, False), ends(plain, False))                 # the other houses: not a year moved
        self.assertIn((first["subject"], houses.ends(7, row(w, name.capitalize()), int(first["subject"][-1]), N)),
                      ends(ruled, True))                                         # the spared head lives out its years
        for subject, year in ends(ruled, True) + ends(plain, True):              # and every head keeps its own year
            self.assertEqual(year, houses.ends(7, row(w, name.capitalize()), int(subject.split(":")[4]), N), subject)
        self.assertGreater(len(ends(ruled, True)), 3)

    def test_a_held_house_is_worked_by_the_clock_and_nothing_is_offered_for_it(self):
        r = run(years=600, over={**BARREN, "fall": 5000})
        self.assertEqual([e for e in r.told() if "fenn" in e["subject"]], [])
        fenn = row(world(), "Fenn")
        self.assertEqual(r.state.lists["house_band"][5], houses.holds(7, fenn, 600, N))
        self.assertGreaterEqual(r.state.lists["house_band"][5], 3)
        self.assertEqual(r.state.lists["seat_holder"][2], 5)
        law = book()                                                             # the DM may still end it
        law.add("pin", 100, "It is written.", MADE, event="house ends", subject="house:birch:fenn",
                line="House Fenn of Birch was struck from the rolls.")
        ruled = run(years=110, law=law)
        self.assertEqual([(e["year"], e["causes"]) for e in told(ruled, "house ends")], [(100, ["the DM's pin"])])
        self.assertEqual((ruled.state.lists["house_stage"][5], ruled.faults), (houses.ENDED, []))

    def test_a_ruling_that_breaks_the_numbers_is_refused_by_name(self):
        law = book()
        law.add("number", 5, "Wilder.", MADE, name="jitter", value=80)
        r = run(years=4, law=law)
        refusal(self, ValueError, lambda: r.to(6, law),
                "a ruling on the numbers of houses: jitter must be a whole number from 0 to 49")
        law = book()
        law.add("number", 5, "Slower.", MADE, name="strength_step", value=1)
        self.assertNotEqual(run(years=30, law=law).chain[30], run(years=30).chain[30])


class HousesSeats(unittest.TestCase):
    def passes(self, r, name):
        return [(e["year"], e["other"]) for e in told(r, "seat passes", name)]

    def test_a_seat_by_blood_stays_in_the_house_and_goes_to_its_younger_line_when_it_ends(self):
        self.assertEqual(self.passes(run(years=300), "seat:amber:the crown"), [])
        law = book()
        law.add("pin", 60, "A night of feud.", MADE, event="house ends", subject="house:amber:alder",
                line="House Alder of Amber was wiped out in one night.")
        r = run(years=90, law=law)
        e = told(r, "seat passes", "seat:amber:the crown")[0]
        self.assertEqual((e["year"], e["other"], e["causes"]), (60, "house:amber:bryn", ["the elder line ended"]))
        self.assertEqual(e["line"], "House Bryn took the crown of Amber.")
        self.assertEqual((r.state.lists["seat_holder"][0], r.faults), (1, []))
        self.assertEqual(len(told(r, "seat passes", "seat:amber:the crown")), 1)
        early = book()                                                           # before the younger line has risen
        early.add("pin", 20, "A night of feud.", MADE, event="house ends", subject="house:amber:alder",
                  line="House Alder of Amber was wiped out in one night.")
        r = run(years=30, law=early)
        self.assertEqual([(e["year"], e["other"], e["causes"]) for e in told(r, "seat passes", "seat:amber:the crown")],
                         [(20, "house:amber:corr", ["the choice of the houses"])])

    def test_a_dropped_passing_leaves_the_seat_where_it_was_and_never_means_never(self):
        law = book()
        law.add("pin", 60, "A night of feud.", MADE, event="house ends", subject="house:amber:alder",
                line="House Alder of Amber was wiped out in one night.")
        law.add("drop", 60, "The crown waits.", MADE, event="seat passes", subject="seat:amber:the crown", until=69)
        r = run(years=80, law=law)
        self.assertEqual(self.passes(r, "seat:amber:the crown"), [(70, "house:amber:bryn")])
        self.assertEqual(r.to(69, law).lists["seat_holder"][0], 0)               # still in the ended house's name
        never = book()
        never.add("drop", 1, "The chair has always been a Dace.", MADE, event="seat passes",
                  subject="seat:birch:the chair", until=600)
        r = run(years=600, law=never)
        self.assertEqual((self.passes(r, "seat:birch:the chair"), r.state.lists["seat_holder"][1]), ([], 3))
        self.assertEqual(r.state.lists["seat_terms"][6 + 3], 1 + 600 // N["term"])
        self.assertEqual(r.faults, [])

    def test_a_seat_by_choice_is_chosen_once_a_term_and_not_once_a_year(self):
        r = run(years=600)
        got = self.passes(r, "seat:birch:the chair")
        self.assertTrue(got and all(year % N["term"] == 0 for year, _ in got), got)
        self.assertLessEqual(len(got), 600 // N["term"])
        keys = [h["key"] for h in houses.cast(world())[1]]
        self.assertEqual(r.state.lists["seat_holder"][1], keys.index(got[-1][1]))
        self.assertLessEqual({other for _, other in got}, {"house:birch:dace", "house:birch:elm"})   # never the held
        self.assertEqual(sum(r.state.lists["seat_terms"][6:12]), 1 + 600 // N["term"])       # a term a choosing
        held = world()
        held["houses"][3]["held"] = True                   # the holder is a held line: its seat is never put to choice
        self.assertEqual(self.passes(run(held, years=300), "seat:birch:the chair"), [])

    def test_the_choice_by_hand_strength_then_earlier_terms_then_the_key(self):
        w = {"realms": ["Amber"], "houses": [house("Alder"), house("Bryn"), house("Corr")],
             "seats": [seat("the chair", 0, "choice")]}
        flat = {"luck": 0, "fall": 0, "heirs_none": 0, "heirs_one": 1000, "heirs_two": 0, "heir_worth": 0, "term": 10}
        r = run(w, years=25, over=flat)                    # an empty seat is filled at once; all of one strength and
        self.assertEqual(self.passes(r, "seat:amber:the chair"), [(1, "house:amber:alder")])   # no luck: the first key
        self.assertEqual(r.state.lists["seat_terms"], [3, 0, 0])                 # chosen again at 10 and 20: no event
        self.assertEqual(r.state.lists["house_strength"], [300, 0, 0])
        r = run(w, years=1, over={**flat, "luck": 1000})
        draws = [chance.draws(7, "seats", 1, "choice", "seat:amber:the chair", f"house:amber:{name}")[0]
                 for name in ("alder", "bryn", "corr")]
        self.assertEqual(self.passes(r, "seat:amber:the chair")[0][1],
                         "house:amber:" + ("alder", "bryn", "corr")[draws.index(max(draws))])
        w["houses"][0]["founder"] = 9                      # Alder's first head ends early and the next is not of age:
        trust = run(w, years=1, over={**flat, "young": 100, "trust_cost": 0})    # a house in trust is weighed down
        self.assertEqual(self.passes(trust, "seat:amber:the chair"), [(1, "house:amber:alder")])
        cost = run(w, years=10, over={**flat, "young": 100, "seat_worth": 0, "sway": 0, "trust_cost": 1})
        self.assertEqual(told(cost, "house in trust")[0]["year"], 9)
        self.assertEqual(self.passes(cost, "seat:amber:the chair"),
                         [(1, "house:amber:alder"), (10, "house:amber:bryn")])

    def test_a_standing_seat_passes_only_by_the_dm_s_pin(self):
        self.assertEqual(self.passes(run(years=600, over={"fall": 200}), "seat:birch:the old throne"), [])
        law = book()
        law.add("pin", 77, "The throne is filled.", MADE, event="seat passes", subject="seat:birch:the old throne",
                other="house:birch:elm", line="House Elm was raised to the old throne of Birch.")
        r = run(years=80, law=law)
        e = told(r, "seat passes", "seat:birch:the old throne")[0]
        self.assertEqual((e["year"], e["other"], e["causes"], e["rank"]),
                         (77, "house:birch:elm", ["the DM's pin"], 1))
        self.assertEqual(e["line"], "House Elm was raised to the old throne of Birch.")
        self.assertEqual((r.state.lists["seat_holder"][2], r.faults), (4, []))
        lost = book()                                                            # a pin naming no house still stands
        lost.add("pin", 5, "Who?", MADE, event="seat passes", subject="seat:birch:the old throne",
                 other="house:birch:nobody", line="A stranger took the old throne of Birch.")
        r = run(years=6, law=lost)
        self.assertEqual((told(r, "seat passes")[0]["causes"], r.state.lists["seat_holder"][2]),
                         (["no cause found"], 5))

    def test_before_contact_no_seat_crosses_a_realm_s_edge(self):
        w = {"realms": ["Amber", "Birch"], "houses": [house("Alder"), house("Dace", 1), house("Elm", 1)],
             "seats": [seat("the crown", 0, "choice", "Alder")]}
        law = book()
        law.add("pin", 10, "A night of feud.", MADE, event="house ends", subject="house:amber:alder",
                line="House Alder of Amber was wiped out in one night.")
        self.assertEqual(self.passes(run(w, years=100, law=law), "seat:amber:the crown"), [])
        apart = run(w, years=100, law=law, more={"contact": [1, 0, 0, 1]}, shared=("contact",))
        self.assertEqual(self.passes(apart, "seat:amber:the crown"), [])
        one_way = run(w, years=100, law=law, more={"contact": [1, 1, 0, 1]}, shared=("contact",))   # Amber reaches out
        self.assertEqual(self.passes(one_way, "seat:amber:the crown"), [])
        met = run({**w, "shared": ["people", "contact"]}, years=100, law=law,
                  more={"contact": [1, 0, 1, 1], "people": [500, 900]})
        got = self.passes(met, "seat:amber:the crown")
        self.assertEqual(got[0][0], 10)
        self.assertTrue(all(other.startswith("house:birch:") for _, other in got))
        self.assertEqual((met.faults, met.state.lists["people"], met.state.lists["contact"]),
                         ([], [500, 900], [1, 0, 1, 1]))
        self.assertEqual([s.last for s in houses.steps(w)], [("seat_holder",), ()])         # with none, none is read
        self.assertRaises(ValueError, run, w, 1, 7, None, None, None, ("contact",))        # named but not in the state

    def test_the_command_runs_a_made_up_world_and_prints_its_chain(self):
        def ask(*flags):
            return captured(houses.main, list(flags))
        code, text, err = ask("--years", "130")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(ask("--years", "130")[1], text)
        last = text.strip().splitlines()[-1]
        self.assertRegex(last, r"^Chain [0-9a-f]{64}$")
        for word in ("made-up world", "no model is called", "world_houses is on", "Years 100 to 199",
                     "Year 120: House Bryn rose in Amber.", "The yearly checker found no fault.",
                     "the old throne of Cedar"):
            self.assertIn(word, text)
        self.assertNotEqual(ask("--years", "130", "--seed", "8")[1].strip().splitlines()[-1], last)
        for flags, word in ((("--fall", "x"), "--fall must be given one whole number"), (("--years", "-1"), "--years"),
                            (("--jitter", "60"), "jitter must be a whole number from 0 to 49"),
                            (("--bent", "1"), "the command has no such flag")):
            code, text, err = ask(*flags)
            self.assertEqual((code, text, len(err.strip().splitlines())), (1, "", 1), flags)
            self.assertIn(word, err)
        houses.cast(houses.made_up())


if __name__ == "__main__":
    unittest.main()
