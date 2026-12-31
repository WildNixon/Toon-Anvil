"""The yearly turn's kernel: one chance
function, the store of numbers and its fingerprint, the year's steps and their order, the DM's rulings as the
saved game, replay, the yearly checker and one shape of event. Every world here is made up in the test: no map file
is read, no model is asked, and nothing is written outside a scratch folder."""
import ast
import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from .helpers import ROOT, fresh_python, refusal, REPO
from .test_living_hexes import clean

from worldengine import chance, events, hexes, rulings, turn
from worldengine.state import State, link

FILES = ("chance.py", "state.py", "events.py", "turn.py", "rulings.py")


def grow(hand):
    """A made-up rule: each land gains a tenth of the room it has left, and a land that fills says so."""
    people, room = hand.write("people"), hand.last("room")
    for i, was in enumerate(hand.last("people")):
        people[i] = was + (room[i] - was) // 10
        if was < room[i] <= people[i] + 9 and hand.offer("full", f"land {'abc'[i]}", "The land can feed no more."):
            people[i] = room[i]


def luck(hand):
    """A made-up rule with chance in it: a bad harvest one year in five takes a twentieth of a land's people."""
    people = hand.write("stock")
    for i, was in enumerate(hand.now("people")):
        people[i] = was
        if hand.under("harvest", i, odds=hand.number("bad"), out_of=1000):
            if hand.offer("famine", f"land {'abc'[i]}", "The harvest failed and many went hungry.",
                          causes=("a failed harvest",), rank=2):
                people[i] = was - was // 20
    for pin in hand.pinned("famine"):
        if hand.offer("famine", pin["subject"], pin["line"], causes=("the DM's pin",), rank=1):
            i = "abc".index(pin["subject"][-1])
            people[i] = hand.now("people")[i] // 2


STEPS = [turn.Step("grow", grow, last=("people", "room"), writes=("people",)),
         turn.Step("luck", luck, now=("people",), writes=("stock",))]
BASE = {"bad": 200}


def world():
    return State(0, {"people": [100, 4000, 90000], "room": [5000, 5000, 100000], "stock": [0, 0, 0]})


def book(seed=7):
    return rulings.Rulings(seed, "made-up rules", "n" * 8, "m" * 8)


def ships_on(case, on, switch):
    """A part of the yearly turn: its switch ships on, and only a true true in config/pipeline.json is on."""
    case.assertIs(json.loads((ROOT / "config" / "pipeline.json").read_text(encoding="utf-8"))[switch], True)
    case.assertIs(on(), True)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "config").mkdir()
        for text, want in ((f'{{"{switch}": true}}', True), (f'{{"{switch}": 1}}', False), ("{}", False), ("{", False),
                           (f'{{"{switch}": "yes"}}', False), (f'["{switch}"]', False), ("", False), ("[" * 100000, False),
                           (f'{{"{switch}": true, "{switch}": false}}', False), (f'{{"{switch}": false}}', False),
                           (f'{{"{switch}": tr', False),
                           ('{"world_turn": true}', switch == "world_turn")):
            (Path(tmp) / "config" / "pipeline.json").write_text(text, encoding="utf-8")
            case.assertIs(on(Path(tmp)), want, text)
        case.assertIs(on(Path(tmp) / "nowhere"), False)


FAMILY = ("chance", "state", "events", "turn", "rulings", "age", "houses", "relations",
          "land", "graph", "rates", "granary", "grievance", "trade", "sickness", "choices", "fronts",
          "campaign", "commander", "weather", "cycles", "towns", "digest", "pins", "compare", "sweep",
          "places", "tellings", "sheet", "kin", "history")


def bad_numbers(case, part, rows):
    """A numbers file of the part holding each of these texts is refused in one line that opens
    with the file's name and holds the words."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / part.FILE
        path.parent.mkdir()
        for text, word in rows:
            path.write_text(text, encoding="utf-8")
            case.assertTrue(refused(case, word, lambda: part.numbers(Path(tmp))).startswith(path.name + ": "), text)


def shipped(case, part, imports=("argparse", "sys"), froms=None, exact=False, mark=""):
    """A part of the yearly turn as it ships: the file is clean and imports little, its switch is on
    (ships_on), and its numbers are its defaults, with a file and with none, each held to limits and told of in the note
    (as its name and `mark`). exact: every one of `imports` is imported."""
    path = Path(part.__file__)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    with case.subTest("the file"):
        case.assertEqual(clean(path), [])
        named = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        case.assertLessEqual(named, set(imports))
        case.assertTrue(not exact or named == set(imports), named)
        if froms is not None:
            case.assertLessEqual({n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}, set(froms))
    with case.subTest("the switch"):
        switch = Path(part.FILE).stem
        ships_on(case, getattr(part, "on", lambda root=ROOT: turn.on(root, switch)), switch)
    with case.subTest("the numbers"):
        case.assertEqual(part.numbers(), part.DEFAULTS)
        case.assertEqual(part.numbers(Path(tempfile.gettempdir()) / "nowhere"), part.DEFAULTS)         # no file
        case.assertEqual(sorted(part.LIMITS), sorted(part.DEFAULTS))
        note = json.loads((ROOT / part.FILE).read_text(encoding="utf-8"))["note"]
        case.assertIn("PROVISIONAL", note)
        case.assertEqual([key for key in part.DEFAULTS if key + mark not in note], [])                 # each is explained


def told(run, kind, subject=None):
    return [e for e in run.told() if e["kind"] == kind and subject in (None, e["subject"])]


def refused(case, word, work):
    """`work` stops with a ValueError of one line that holds `word`."""
    with case.assertRaises(ValueError) as e:
        work()
    case.assertIn(word, str(e.exception))
    case.assertNotIn("\n", str(e.exception))
    return str(e.exception)


class TurnChance(unittest.TestCase):
    def test_a_draw_is_the_bytes_the_note_writes_down(self):
        raw = hashlib.sha256(b"s" + struct.pack("<q", 6) + b"chance" + b"i" + struct.pack("<q", 7)
                             + b"s" + struct.pack("<q", 3) + b"war" + b"i" + struct.pack("<q", 12)).digest()
        self.assertEqual(chance.draws(7, "war", 12, count=2),
                         [int.from_bytes(raw[:4], "little"), int.from_bytes(raw[4:8], "little")])

    def test_keys_that_would_run_together_do_not(self):
        self.assertNotEqual(chance.draws(1, "ab", "c"), chance.draws(1, "a", "bc"))
        self.assertNotEqual(chance.draws(1, "a|b"), chance.draws(1, "a", "b"))
        self.assertNotEqual(chance.draws(1, 12, 3), chance.draws(1, 1, 23))

    def test_the_same_in_another_process_with_another_hash_seed(self):
        code = "from worldengine import chance; print(chance.draws(99, 'harvest', 'Amber', 412, count=8))"
        got = {subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, check=True,
                              env={"PYTHONHASHSEED": seed, "SYSTEMROOT": "C:\\Windows"}).stdout for seed in "17"}
        self.assertEqual(got, {str(chance.draws(99, "harvest", "Amber", 412, count=8)) + "\n"})

    def test_picks_and_odds_stay_in_range_and_fall_about_evenly(self):
        picks = [chance.pick(3, "p", i, of=6) for i in range(6000)]
        self.assertEqual(set(picks), set(range(6)))
        self.assertTrue(all(850 < picks.count(n) < 1150 for n in range(6)))
        hits = sum(chance.under(3, "u", i, odds=1, out_of=4) for i in range(8000))
        self.assertTrue(1850 < hits < 2150, hits)
        self.assertFalse(any(chance.under(3, "u", i, odds=0, out_of=9) for i in range(200)))
        self.assertTrue(all(chance.under(3, "u", i, odds=9, out_of=9) for i in range(200)))

    def test_what_is_refused(self):
        for bad in (lambda: chance.draws(1, count=9), lambda: chance.draws(1, count=0), lambda: chance.pick(1, of=0),
                    lambda: chance.under(1, odds=5, out_of=4), lambda: chance.under(1, odds=1, out_of=0)):
            self.assertRaises(ValueError, bad)

    def test_the_kernel_holds_no_decimal_no_clock_and_no_chance_of_its_own(self):
        for name in FILES:
            self.assertEqual(clean(ROOT / name), [], name)


class TurnState(unittest.TestCase):
    def test_packed_and_opened_again_it_is_the_same_state(self):
        s = State(412, {"people": [5, -3, 2 ** 62], "rung": [], "héx": [1]})
        back = State.unpack(s.pack())
        self.assertEqual((back.year, back.lists), (412, s.lists))
        self.assertEqual(back.mark(), s.mark())
        self.assertEqual(s.differs(back), "")

    def test_the_packed_bytes_by_hand(self):
        raw = State(3, {"b": [7], "a": []}).pack()
        want = b"TAWH" + struct.pack("<qqq", 1, 3, 2) + struct.pack("<q", 1) + b"a" + struct.pack("<q", 0) \
            + struct.pack("<q", 1) + b"b" + struct.pack("<qq", 1, 7)
        self.assertEqual(raw, want)

    def test_one_changed_number_changes_the_fingerprint_and_is_named(self):
        a, b = State(9, {"people": [1, 2, 3], "room": [4]}), State(9, {"people": [1, 2, 4], "room": [4]})
        self.assertNotEqual(a.mark(), b.mark())
        self.assertEqual(a.differs(b), "In year 9 the list people differs.")
        self.assertEqual(a.differs(State(8, a.lists)), "The years differ: 9 and 8.")
        self.assertIn("only one of the two has the list", a.differs(State(9, {"people": [1, 2, 3]})))
        self.assertNotEqual(State(1, {"ab": [], "c": [1]}).mark(), State(1, {"a": [], "bc": [1]}).mark())

    def test_the_order_the_lists_were_given_in_does_not_matter(self):
        self.assertEqual(State(1, {"a": [1], "b": [2]}).mark(), State(1, {"b": [2], "a": [1]}).mark())
        self.assertEqual(State(1, {"a": [1], "b": [2]}).pack(), State(1, {"b": [2], "a": [1]}).pack())

    def test_what_is_refused(self):
        for lists in ({"a": [1.5]}, {"a": [True]}, {"a": [2 ** 63]}, {" a": [1]}, {"": [1]}):
            self.assertRaises(ValueError, State, 1, lists)
        self.assertRaises(ValueError, State, -1, {})
        good = State(2, {"a": [1, 2]}).pack()
        for raw, word in ((b"NOPE" + good[4:], "not a saved year"), (good[:-3], "cut short"), (good + b"x", "left over"),
                          (good[:4] + struct.pack("<q", 2) + good[12:], "format 2")):
            refusal(self, ValueError, lambda: State.unpack(raw), word)

    def test_the_chain_tells_two_histories_apart_from_the_year_they_part(self):
        a = link(link("s", State(1, {"p": [1]})), State(2, {"p": [2]}))
        b = link(link("s", State(1, {"p": [1]})), State(2, {"p": [3]}))
        self.assertNotEqual(a, b)
        self.assertEqual(link("s", State(1, {"p": [1]})), link("s", State(1, {"p": [1]})))


class TurnYear(unittest.TestCase):
    def test_a_year_by_hand(self):
        after, out, notes = turn.turn(world(), STEPS[:1], 7)
        self.assertEqual((after.year, after.lists["people"]), (1, [590, 4100, 91000]))
        self.assertEqual((out, notes), ([], []))

    def test_last_year_s_state_is_left_as_it_was(self):
        before = world()
        was = before.mark()
        turn.turn(before, STEPS, 7, base=BASE)
        self.assertEqual(before.mark(), was)

    def test_two_hundred_years_of_no_steps_change_nothing_but_the_year(self):
        s = world()
        for _ in range(200):
            s, out, _ = turn.turn(s, [], 7)
            self.assertEqual(out, [])
        self.assertEqual((s.year, s.lists), (200, world().lists))

    def test_the_same_twice_and_in_another_process(self):
        run_a, run_b = turn.Run(world(), STEPS, 7, BASE), turn.Run(world(), STEPS, 7, BASE)
        run_a.to(120)
        run_b.to(120)
        self.assertEqual(run_a.chain, run_b.chain)
        code = ("import tests.worldengine.test_world_turn as t; from worldengine import turn; "
                "r = turn.Run(t.world(), t.STEPS, 7, t.BASE); r.to(120); print(r.chain[120])")
        for seed in "39":
            self.assertEqual(fresh_python(self, code, "", seed), run_a.chain[120])
        other = turn.Run(world(), STEPS, 8, BASE)
        other.to(120)
        self.assertNotEqual(other.chain[120], run_a.chain[120])

    def test_steps_that_cannot_be_a_year_are_refused_by_name(self):
        nothing = lambda hand: None
        lists = world().lists
        for steps, word in (
                ([turn.Step("a", nothing, writes=("people",)), turn.Step("b", nothing, writes=("people",))],
                 "steps a and b both write people"),
                ([turn.Step("a", nothing, now=("people",)), turn.Step("b", nothing, writes=("people",))],
                 "step a reads this year's people before any step has written it"),
                ([turn.Step("a", nothing, last=("herds",))], "step a names the list herds"),
                ([turn.Step("a", nothing), turn.Step("a", nothing)], "two steps are named a")):
            refusal(self, ValueError, lambda: turn.order(steps, lists), word)
        self.assertRaises(ValueError, turn.Step, "a", nothing, every=0)
        self.assertRaises(ValueError, turn.Step, " ", nothing)

    def test_a_step_may_touch_only_what_it_said_it_would(self):
        for work, word in ((lambda h: h.write("room"), "writes room"), (lambda h: h.last("stock"), "last year's stock"),
                           (lambda h: h.now("people"), "this year's people")):
            refusal(self, PermissionError,
                    lambda: turn.turn(world(), [turn.Step("sly", work, last=("people",), writes=("people",))], 7), word)

    def test_a_slow_step_runs_only_in_its_years(self):
        def count(hand):
            hand.write("stock")[0] += 1
        run = turn.Run(world(), [turn.Step("tally", count, writes=("stock",), every=10)], 7)
        self.assertEqual(run.to(9).lists["stock"][0], 0)
        self.assertEqual(run.to(35).lists["stock"][0], 3)

    def test_the_switch_ships_on_and_only_a_true_true_is_on(self):
        ships_on(self, turn.on, "world_turn")


class TurnEvents(unittest.TestCase):
    def test_an_event_s_shape(self):
        e = events.make("war", "Amber", 412, "Amber marched on Birch over the pass.", other="Birch", ends=414,
                        causes=("the closed pass", "an old grudge"), rank=1)
        self.assertEqual(events.name(e), ("war", "Amber", "Birch", 412))
        self.assertEqual((e["ends"], e["causes"][0], e["fit"]), (414, "the closed pass", True))
        self.assertEqual(events.make("flood", "Birch", 3, "The river rose.")["causes"], ["by chance"])

    def test_what_is_refused(self):
        for bad in (dict(line="It cost 400 lives."), dict(line=" "), dict(kind=""), dict(subject=" "), dict(ends=2),
                    dict(rank=4), dict(year=-1), dict(causes=("",)), dict(other=None)):
            given = {"kind": "war", "subject": "Amber", "year": 5, "line": "A war began.", **bad}
            self.assertRaises(ValueError, lambda: events.make(**given))

    def test_a_hold_forbids_its_kind_for_its_subject_over_its_years_and_no_more(self):
        hold = [{"kind": "war", "subject": "Amber", "other": "", "since": 10, "until": 12}]
        war = lambda **k: events.make(**{"kind": "war", "subject": "Amber", "year": 11, "line": "A war began.", **k})
        self.assertTrue(events.held(hold, war()))
        self.assertTrue(events.held(hold, war(year=10)) and events.held(hold, war(year=12, other="Birch")))
        for free in (war(year=9), war(year=13), war(subject="Birch"), war(kind="famine")):
            self.assertFalse(events.held(hold, free))
        narrow = [{**hold[0], "other": "Birch"}]
        self.assertTrue(events.held(narrow, war(other="Birch")))
        self.assertFalse(events.held(narrow, war(other="Cedar")))

    def test_the_chronicle_is_by_century_in_order_and_leaves_out_what_is_unfit(self):
        told = [events.make("war", "Amber", 205, "A war began.", rank=1),
                events.make("flood", "Birch", 199, "The river rose.", rank=3),
                events.make("plot", "Cedar", 201, "A secret was kept.", rank=1, fit=False),
                events.make("fair", "Birch", 205, "A fair was held.", rank=2)]
        self.assertEqual(events.chronicle(told), {1: ["Year 199: The river rose."],
                                                  2: ["Year 205: A war began.", "Year 205: A fair was held."]})
        self.assertEqual(events.chronicle(told, below=1), {2: ["Year 205: A war began."]})


class TurnRulings(unittest.TestCase):
    def test_a_drop_stops_the_event_and_the_world_goes_another_way(self):
        plain = turn.Run(world(), STEPS, 7, BASE)
        plain.to(60)
        first = next(e for e in plain.told() if e["kind"] == "famine")
        b = book()
        b.add("drop", first["year"], "No famine so soon.", "2026-12-23", event="famine", subject=first["subject"])
        ruled = turn.Run(world(), STEPS, 7, BASE)
        ruled.to(60, b)
        self.assertNotIn(events.name(first), [events.name(e) for e in ruled.told()])
        self.assertEqual(ruled.chain[first["year"] - 1], plain.chain[first["year"] - 1])
        self.assertNotEqual(ruled.chain[first["year"]], plain.chain[first["year"]])

    def test_a_keep_holds_the_event_in_place_when_an_earlier_ruling_shifts_the_rest(self):
        plain = turn.Run(world(), STEPS, 7, BASE)
        plain.to(60)
        famines = [e for e in plain.told() if e["kind"] == "famine"]
        b = book()
        b.add("keep", famines[2]["year"], "This one is kept.", "2026-12-23", event="famine",
              subject=famines[2]["subject"], line=famines[2]["line"])
        b.add("number", 1, "Harvests fail less often.", "2026-12-23", name="bad", value=0)
        ruled = turn.Run(world(), STEPS, 7, BASE)
        ruled.to(60, b)
        self.assertEqual([events.name(e) for e in ruled.told() if e["kind"] == "famine"], [events.name(famines[2])])
        self.assertEqual([e["causes"] for e in ruled.told() if e["kind"] == "famine"], [["the DM's pin"]])

    def test_a_pin_no_step_answers_still_stands_and_says_it_has_no_cause(self):
        b = book()
        b.add("pin", 5, "The DM says so.", "2026-12-23", event="eclipse", subject="the sky",
              line="The sky went dark at noon.")
        run = turn.Run(world(), STEPS, 7, {"bad": 0}, check=turn.judge)
        run.to(6, b)
        self.assertEqual([(e["kind"], e["causes"]) for e in run.events[5]], [("eclipse", ["no cause found"])])
        self.assertFalse(run.events[5][0]["fit"])                        # no step looked at it: no writer is told it
        self.assertIn("nothing in the world as it was brought it about", run.notes[5][0])
        self.assertEqual(run.faults, [])

    def test_replay_from_a_saved_year_equals_a_straight_run(self):
        b = book()
        b.add("number", 75, "A hard age begins.", "2026-12-23", name="bad", value=600)
        straight = turn.Run(world(), STEPS, 7, BASE, every=1000)
        straight.to(150, b)
        run = turn.Run(world(), STEPS, 7, BASE, every=25)
        run.to(150)
        before = run.worked
        run.to(150, b)
        self.assertEqual(run.worked - before, 100)             # from the saved year 50: the one of 75 is stale
        self.assertEqual(run.chain, straight.chain)
        self.assertEqual(run.told(), straight.told())

    def test_stop_and_go_on_equals_a_straight_run(self):
        straight = turn.Run(world(), STEPS, 7, BASE)
        straight.to(90)
        run = turn.Run(world(), STEPS, 7, BASE)
        self.assertEqual(run.to(90, each=lambda y: y < 40).year, 40)
        run.to(90)
        self.assertEqual(run.chain, straight.chain)
        self.assertEqual(run.to(30).year, 30)                            # back to an earlier year, then on again
        self.assertEqual(run.to(90).mark(), straight.state.mark())

    def test_a_lift_is_as_if_the_ruling_was_never_made(self):
        plain = turn.Run(world(), STEPS, 7, BASE)
        plain.to(80)
        b = book()
        b.add("number", 20, "Try a hard age.", "2026-12-23", name="bad", value=900)
        run = turn.Run(world(), STEPS, 7, BASE)
        run.to(80, b)
        self.assertNotEqual(run.chain[80], plain.chain[80])
        lifted = b.add("lift", 0, "No, as it was.", "2026-12-23", ruling=1)
        self.assertEqual((lifted["year"], b.live()), (20, []))
        run.to(80, b)
        self.assertEqual(run.chain, plain.chain)
        self.assertRaises(ValueError, b.add, "lift", 0, "Again.", "2026-12-23", ruling=1)
        self.assertRaises(ValueError, b.add, "lift", 0, "Lift the lift.", "2026-12-23", ruling=2)

    def test_a_refused_ruling_changes_nothing(self):
        b = book()
        b.add("drop", 4, "No.", "2026-12-23", event="famine", subject="land a")
        was = b.text()
        for bad in (dict(kind="order"), dict(year=-1), dict(reason=" "), dict(made=""), dict(until=3),
                    dict(subject=""), dict(line="x"), dict(kind="keep", line="It cost 40 lives."),
                    dict(kind="number", name="bad", value=2), dict(kind="lift", ruling=9),
                    dict(reason="half a letter \ud83d"), dict(kind="keep", line="Yes.", year=0),
                    dict(kind="pin", line="Yes.", year=0)):
            given = {"kind": "drop", "year": 4, "reason": "r", "made": "d", "event": "famine", "subject": "land a", **bad}
            self.assertRaises(ValueError, lambda: b.add(**given))
        self.assertEqual(b.text(), was)

    def test_the_file_is_added_to_and_never_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rulings.jsonl"
            b = book()
            b.add("drop", 4, "No famine yet.", "2026-12-23", event="famine", subject="land a", until=9)
            b.store(path)
            b.add("keep", 12, "Yes.", "2026-12-24", event="full", subject="land b", line="The land can feed no more.")
            b.store(path)
            back = rulings.Rulings.read(path)
            self.assertEqual((back.head, back.lines), (b.head, b.lines))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8").splitlines()[0])["seed"], 7)
            other = book()
            other.add("drop", 5, "Another history.", "2026-12-23", event="famine", subject="land a")
            self.assertRaises(ValueError, other.store, path)
            self.assertEqual(rulings.Rulings.read(path).lines, b.lines)
            for text, word in (('{"format": 2, "seed": 1, "rules": "r", "numbers": "n", "map": "m"}\n', "format 2"),
                               ('{"seed": 1}\n', "first line"), ("not json\n", "cannot be read"), ("", "first line")):
                path.write_text(text, encoding="utf-8")
                refusal(self, ValueError, lambda: rulings.Rulings.read(path), word)


    def test_a_write_that_is_cut_off_leaves_the_old_file_and_any_reason_can_be_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, b = Path(tmp) / "rulings.jsonl", book()
            b.add("number", 4, "Pasted\u2028in\u0085two\r\nlines.", "2026-12-23", name="bad", value=1)
            b.store(path)
            self.assertEqual(rulings.Rulings.read(path).lines, b.lines)
            was = path.read_bytes()
            b.add("number", 5, "Again.", "2026-12-23", name="bad", value=2)
            with mock.patch("os.replace", side_effect=OSError("the machine stopped")):
                self.assertRaises(OSError, b.store, path)
            self.assertEqual((path.read_bytes(), [p.name for p in Path(tmp).iterdir()]), (was, [path.name]))

    def test_a_file_put_in_order_by_hand_or_made_under_other_rules_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, b = Path(tmp) / "rulings.jsonl", book()
            for name in "abc":
                b.add("drop", 4, "No.", "2026-12-23", event="famine", subject=f"land {name}")
            b.add("lift", 4, "Yes after all.", "2026-12-23", ruling=2)
            rows = b.text().splitlines(keepends=True)
            b.store(path)
            filed = rulings.Rulings.read(path)
            path.write_text("".join(rows[:1] + rows[2:]), encoding="utf-8")
            refusal(self, ValueError, lambda: rulings.Rulings.read(path), "rulings.jsonl: ruling 1 is numbered 2")
        same = {"rules": "made-up rules", "numbers": "n" * 8, "map": "m" * 8}
        turn.Run(world(), STEPS, 7, BASE, tied=same).to(5, filed)
        for tied, word in ((None, "the rules and numbers and map they"), ({**same, "map": "x"}, "map is mmmmmmmm"),
                           ({"rules": "made-up rules", "numbers": "n" * 8}, "came from a file, and the map they are")):
            refusal(self, ValueError, lambda: turn.Run(world(), STEPS, 7, BASE, tied=tied).to(5, filed), word)
        for seed, tied, word in ((8, same, "seed is 7, not 8"), (7, {**same, "map": "x"}, "map is mmmmmmmm, not x"),
                                 (7, {**same, "numbers": "x"}, "numbers is"), (7, {**same, "rules": "x"}, "rules is")):
            refusal(self, ValueError, lambda: turn.Run(world(), STEPS, seed, BASE, tied=tied).to(5, b), word)


class TurnCheck(unittest.TestCase):
    def test_a_sound_long_run_has_no_fault(self):
        run = turn.Run(world(), STEPS, 7, BASE, check=lambda a, b, out, rules: turn.judge(
            a, b, out, rules, kept=("room",), bounds={"people": (0, 100000), "stock": (0, 100000)}))
        run.to(1600)
        self.assertEqual(run.faults, [])
        self.assertTrue(len(run.saved) == 65 and len(run.chain) == 1601)

    def test_each_fault_is_caught_by_name(self):
        before = world()
        after, out, _ = turn.turn(before, STEPS[:1], 7)
        self.assertEqual(turn.judge(before, after, out, kept=("room",)), [])
        self.assertIn("the total of people changed", turn.judge(before, after, out, kept=("people",))[0])
        self.assertIn("people[2] is 91,000, outside 0 to 5,000 (1 such)",
                      turn.judge(before, after, out, bounds={"people": (0, 5000)})[0])
        stale = events.make("flood", "land a", 9, "The river rose.")
        self.assertIn("an event is dated 9", turn.judge(before, after, [stale])[0])
        hold = turn.Rules(holds=[{"kind": "flood", "subject": "land a", "other": "", "since": 1, "until": 1}])
        self.assertIn("though the DM dropped it",
                      turn.judge(before, after, [events.make("flood", "land a", 1, "The river rose.")], hold)[0])
        pin = turn.Rules(pins={1: [{"kind": "eclipse", "subject": "the sky", "line": "Dark."}]})
        self.assertIn("the pinned eclipse of the sky is missing", turn.judge(before, after, out, pin)[0])
        self.assertIn("not what a turn leaves", turn.judge(before, State(5, before.lists), [])[0])


if __name__ == "__main__":
    unittest.main()
