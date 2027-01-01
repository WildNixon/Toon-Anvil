"""The joined history: every part alone and all together, the DM's keep, drop and lift, and the
free command. Every world here is made up; no model is asked; what is written goes to a scratch folder."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from .helpers import ROOT, REPO

from worldengine import age, events, history, land, relations, turn
from worldengine.rulings import Rulings
from worldengine.state import State

ALL = [name for name, _switch in history.PARTS]
KEPT = {}


def grounds(name):
    """A part and everything it leans on, and what that leans on."""
    return {name}.union(*[grounds(need) for need in history.LEANS.get(name, ())])


def worked(year):
    """The one long run these tests share (seed 1600, every part), with no ruling, at the end of this year."""
    if not KEPT:
        KEPT["run"] = history.begin(history.made_up(ALL), ALL)
        KEPT["run"].every = 5                            # a ruling then reworks few years before its own
    KEPT["run"].to(year, book(KEPT["run"]))
    return KEPT["run"]


def book(run):
    return Rulings(run.seed, run.tied["rules"], run.tied["numbers"], run.tied["map"])


def world(realms, size, joined=True):
    """A made-up world of any shape: provinces in a row, touching or (joined False) each alone in the sea."""
    word = lambda first, i: first + "aeiou"[i % 5] + "lmnrstv"[i // 5 % 7] + "aeiou"[i // 35]
    names, wide = [word("R", i) for i in range(realms)], 2 if joined else 3
    places = [{"name": word("P", i), "realm": i * realms // size, "room": 3000 + 500 * (i % 7), "zone": i % 2,
               "people": 1000 + 100 * (i % 5), "kind": land.KINDS[i % 6], "coast": i % 3 == 0} for i in range(size)]
    of = [c // wide if c % wide < 2 else -1 for _ in range(2) for c in range(wide * size)]
    total = lambda key: [sum(p[key] for p in places if p["realm"] == r) for r in range(realms)]
    return {"realms": names, "people": total("people"), "room": total("room"), "leaders": [0], "opening": 100,
            "rivers": [(i, i + 1) for i in range(realms - 1)], "routes": [{"name": "Glass Run", "reach": [0]}],
            "provinces": places, "zones": ["the north", "the south"],
            "borders": [(i, i + 1, 3, "sea" if i % 5 == 4 else "land") for i in range(size - 1)] if joined else [],
            "days": [4 * abs(a - b) if joined or a == b else land.FAR for a in range(size) for b in range(size)],
            "sheet": {"wide": wide * size, "tall": 2, "province": of,
                      "room": [places[p]["room"] // 4 if p >= 0 else 0 for p in of]},
            "goods": [{"name": "soft tin", "from": [0], "makes": 600, "wants": 25}],
            "houses": [{"name": "Alder", "realm": r, "founded": 0, "span": 60} for r in range(realms)],
            "seats": [{"name": "the high seat", "realm": r, "way": "blood", "holder": "Alder"} for r in range(realms)],
            "ties": [{"kind": "rival", "a": a, "b": b, "since": 0} for a, b in zip(names, names[1:])]}


class HistoryParts(unittest.TestCase):
    def test_each_part_works_with_no_more_than_its_grounds(self):
        for name in ALL:
            parts = history.able(grounds(name))
            run = history.begin(history.made_up(parts), parts)
            run.to(12)
            self.assertEqual(run.faults, [], name)
            for part in ALL:                             # a part left out leaves no list behind
                own = sys.modules.get(f"worldengine.{part}")
                if part not in parts and own is not None and hasattr(own, "OWN"):
                    self.assertFalse(set(own.OWN) & set(run.state.lists), (name, part))

    def test_a_missing_ground_and_an_unknown_part_are_refused_by_name(self):
        for name, needs in sorted(history.LEANS.items()):
            for need in needs:
                with self.assertRaisesRegex(ValueError, f"{name} needs {need}: turn on its switch, world_"):
                    history.able(grounds(name) - {need})
        with self.assertRaisesRegex(ValueError, "no part called tides"):
            history.able(["tides"])
        self.assertEqual(history.able(ALL[::-1]), ALL)

    def test_with_every_part_off_it_is_the_age_s_own_run(self):
        made = land.made_up()
        lists, steps, base = age.joined(made, alone=True)
        own, run = turn.Run(State(0, lists), steps, 1600, base), history.begin(history.made_up([]), [])
        own.to(620), run.to(620)
        self.assertGreater(len(own.told()), 5)
        self.assertEqual(run.told(), own.told())
        self.assertEqual({n: run.state.lists[n] for n in lists}, own.state.lists)
        self.assertEqual(sorted(run.state.lists), sorted([*lists, "holder"]))

    def test_every_list_has_bounds_and_the_switches_choose_the_parts(self):
        lists, _, _, edges = history.joined(history.made_up(ALL), ALL)
        self.assertEqual(sorted(edges), sorted(lists))
        with tempfile.TemporaryDirectory() as tmp:
            for on, want in (((), []), (("world_kin",), []), (("world_turn", "world_age", "world_kin", "world_houses"),
                                                              ["houses", "kin"])):
                switches(tmp, *on)
                self.assertEqual(history.chosen(Path(tmp)), want)


class HistoryEnemies(unittest.TestCase):
    """Who hates whom in the made-up world: written by hand with no seed, drawn from it with one."""
    def test_with_no_seed_the_world_is_as_it_was(self):
        made, plain = history.made_up(ALL), age.peopled()
        self.assertEqual((made["ties"], made["facts"]), (plain["ties"], plain["facts"]))
        for seed in (0, 1):                              # a seed changes the ties and nothing else
            other = history.made_up(ALL, seed)
            self.assertNotEqual(other["ties"], made["ties"])
            self.assertEqual({**other, "ties": 0, "facts": 0}, {**made, "ties": 0, "facts": 0})

    def test_ten_seeds_ten_worlds_and_each_is_sound_for_every_part(self):
        seen = []
        for seed in range(1, 11):
            made = history.made_up(ALL, seed)
            self.assertEqual(made, history.made_up(ALL, seed))
            self.assertNotIn(made["ties"], seen)
            seen.append(made["ties"])
            at = [made["realms"][p["realm"]] for p in made["provinces"]]             # a river alone carries no army
            near = {frozenset((at[a], at[b])) for a, b, _sides, _how in made["borders"]}
            self.assertEqual([t for t in made["ties"] + made["facts"] if frozenset((t["a"], t["b"])) not in near], [])
            lists, steps, _, _ = history.joined(made, ALL)                           # every part checks the world here
            turn.order(steps, lists)
            self.assertIn("war_field", lists)

    def test_the_app_s_world_is_drawn_and_the_dm_s_names_are_on_its_ties(self):
        sys.path.insert(0, str(REPO / "tools"))
        self.addCleanup(sys.path.remove, str(REPO / "tools"))
        import world_history
        new = ["Vale", "Kesh", "Thane", "Orr", "Marrow", "Skerry", "Low March", "Ash"]
        made = history.made_up(ALL, 4)
        named = world_history._renamed(made, new)
        swap = dict(zip(made["realms"], new))
        for key in ("ties", "facts"):
            self.assertEqual(named[key], [{**t, "a": swap[t["a"]], "b": swap[t["b"]]} for t in made[key]])
        history.joined(named, ALL)
        check = lambda *seed: history.begin(history.made_up(ALL, *seed), ALL, 3)     # and the app asks with its seed
        drawn, plain = check(3), check()
        drawn.to(2), plain.to(2)
        said = world_history._work(3, 2, [])["check"]
        self.assertEqual((said == drawn.chain[2][:16], said == plain.chain[2][:16]), (True, False))


class HistoryRun(unittest.TestCase):
    def test_sixteen_hundred_years_of_every_part(self):
        started = time.time()
        run = worked(1600)
        self.assertLess(time.time() - started, 60)       # about six seconds where it was built
        self.assertEqual((run.faults, run.notes[1600]), ([], []))
        names = [events.name(e) for e in run.told()]
        self.assertEqual(len(names), len(set(names)))    # a ruling names one event and no other
        self.assertEqual(sorted(age.firsts(run.told())), ["colonial", "crossing", "delvers", "refining", "yard"])
        chain, copy = run.chain[640], history.begin(history.made_up(ALL), ALL)
        copy.to(1000, each=lambda year: year != 333)     # stopped in 333, gone on from there
        self.assertEqual(copy.state.year, 333)
        copy.to(640)
        self.assertEqual(copy.chain[640], chain)

    def test_the_same_years_in_two_processes(self):
        said = [subprocess.run([sys.executable, "-m", "worldengine.history", "--all", "--years", "560"], cwd=REPO, text=True,
                               capture_output=True, env={**os.environ, "PYTHONHASHSEED": mix}, timeout=120)
                for mix in ("1", "2")]
        self.assertIn("Chain value: ", said[0].stdout)
        self.assertEqual(said[0].stdout, said[1].stdout)

    def test_worlds_of_other_shapes(self):
        for shape in ((1, 6), (1, 1), (3, 9, False), (9, 64)):
            run = history.begin(world(*shape), ALL, 5)
            run.to(300)
            self.assertEqual(run.faults, [], shape)
            self.assertGreater(sum(run.state.lists["pop"]), 0, shape)


class HistoryRulings(unittest.TestCase):
    def ruled(self, e, how, until):
        run = KEPT["run"]
        law, more = book(run), {"line": e["line"]} if how == "keep" else {}
        law.add(how, e["year"], "a trial", "a day", event=e["kind"], subject=e["subject"], other=e["other"], **more)
        return run, run.to(until, law)

    def test_a_keep_as_offered_changes_nothing_else_and_a_drop_leaves_no_trace(self):
        last = {e["kind"]: e for e in worked(1000).told()}
        self.assertGreater(len(last), 40)
        for kind, e in sorted(last.items()):
            until = e["year"] + 5
            plain = worked(until).state.copy()
            if kind != land.TAKING:                      # the one keep that is to change the world: tried below
                run, state = self.ruled(e, "keep", until)
                self.assertEqual((state.differs(plain), run.notes[e["year"]], run.faults), ("", [], []), kind)
            run, _ = self.ruled(e, "drop", until)
            self.assertNotIn(events.name(e), [events.name(x) for x in run.told()])
            self.assertEqual((run.notes[e["year"]], run.faults), ([], []), kind)

    def test_what_waits_is_of_the_years_asked_for_and_not_ruled_on(self):
        run = worked(900)
        rows = history.waiting(run, book(run), 860, 900)
        self.assertTrue(0 < len(rows) < 80, len(rows))
        self.assertTrue(all(860 <= e["year"] <= 900 and e["rank"] < 3 for e in rows))
        law, one = book(run), {**rows[0], "other": "Amber"}
        law.add("keep", one["year"], "a trial", "a day", event=one["kind"], subject=one["subject"], other="Amber",
                line=one["line"])
        with mock.patch.object(run, "told", lambda: [one, {**one, "other": "Birch"}]):
            self.assertEqual([e["other"] for e in history.waiting(run, law, 860, 900)], ["Birch"])


def switches(root, *on):
    path = Path(root, "config", "pipeline.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({name: True for name in on}), encoding="utf-8")


class HistoryCommand(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.file = Path(tmp.name), Path(tmp.name, "out", "world", "rulings.jsonl")
        switches(tmp.name, "world_turn", "world_age", "world_weather")

    def say(self, *words, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = history.main([*words, "--root", str(self.root)])
        self.assertEqual(got, code, err.getvalue())
        return err.getvalue() if code else out.getvalue()

    def lines(self):
        return [json.loads(row) for row in self.file.read_text(encoding="utf-8").splitlines()]

    def test_the_numbers_stay_as_the_dm_saw_them(self):
        shown = self.say("waiting", "--from", "100", "--to", "300").splitlines()
        self.assertGreater(len(shown), 8)
        for which in ("3", "5", "2"):                    # each ruling after the first would have shifted a fresh count
            said = self.say("drop" if which == "2" else "keep", which, "--why", "it suits", "--years", "50")
            line = self.lines()[-1]
            self.assertIn(f"Year {line['year']}: ", shown[int(which) - 1])
            self.assertIn(f"Ruling {line['n']}: {line['kind']}, year {line['year']}", said)
            if which != "2":
                self.assertIn(line["line"], shown[int(which) - 1])
        before = self.file.read_bytes()
        self.assertIn("ruled on already", self.say("keep", "3", "--why", "again", code=2))
        self.assertIn("name one by its number", self.say("keep", "999", "--why", "x", code=2))
        self.assertIn("name one by its number", self.say("keep", "0", "--why", "x", code=2))
        self.assertIn("the DM's reason", self.say("keep", "4", code=2))
        self.assertEqual(self.file.read_bytes(), before)
        again = self.say("waiting", "--from", "100", "--to", "300")
        self.assertNotIn(shown[2][5:], again)
        self.assertNotIn(shown[1][5:], again)
        plain = self.say("--years", "300").rsplit("Chain value", 1)[1]
        self.assertNotIn("Ruling 1:", self.say("lift", "1", "--why", "no", "--years", "300"))
        self.assertIn("Ruling 2: keep", self.say("--years", "300"))
        self.say("lift", "3", "--why", "no", "--years", "300")
        self.file.unlink()
        fresh = self.say("--years", "300").rsplit("Chain value", 1)[1]
        self.assertNotEqual(plain.split()[1], fresh.split()[1])                      # the drop had changed the years

    def test_rulings_made_under_others_are_refused_and_the_file_is_unchanged(self):
        self.say("waiting", "--from", "1", "--to", "120")
        self.say("keep", "1", "--why", "it suits", "--years", "120")
        before, short = self.file.read_bytes(), ("--years", "120")
        self.assertIn("seed", self.say("lift", "1", "--why", "x", "--seed", "7", *short, code=2))
        self.assertIn("0 are on the list", self.say("keep", "2", "--why", "x", "--seed", "7", *short, code=2))
        with mock.patch.object(age, "numbers", lambda n=age.numbers(): {**n, "spread": n["spread"] + 1}):
            self.assertIn("numbers", self.say("lift", "1", "--why", "x", *short, code=2))
        switches(self.root, "world_turn", "world_age", "world_weather", "world_granary")
        self.assertIn("do not belong here", self.say("lift", "1", "--why", "x", *short, code=2))
        self.assertEqual(self.file.read_bytes(), before)
        switches(self.root)
        self.assertIn("Add --all", self.say(code=2))
        for bad in (("--years", "0"), ("waiting", "--from", "9", "--to", "8"), ("waiting", "--to", "5001")):
            self.assertIn("--from no later than --to", self.say(*bad, "--all", code=2))

    def test_a_taking_kept_moves_the_province(self):
        often = {**relations.numbers(), "war_out_of": 5}                              # many wars, so that a place falls
        with mock.patch.object(relations, "numbers", lambda: often):
            made = history.made_up(ALL)
            run, names = history.begin(made, ALL), [p["name"] for p in made["provinces"]]
            run.to(1600, each=lambda y: all(e["kind"] != land.TAKING for e in run.events[y]))
            e, year = next(e for e in run.told() if e["kind"] == land.TAKING), str(run.state.year)
            holder = lambda: made["realms"][run.state.lists["holder"][names.index(e["subject"])]]
            self.assertNotEqual(holder(), e["other"])    # offered, never applied
            shown = self.say("waiting", "--all", "--from", year, "--to", year).splitlines()
            which = next(row.split(".")[0].strip() for row in shown if e["line"] in row)
            self.say("keep", which, "--all", "--why", "it suits", "--years", "1")
            run.to(int(year), history.saved(run, self.file))
            self.assertEqual((holder(), run.notes[int(year)], run.faults), (e["other"], [], []))

if __name__ == "__main__":
    unittest.main()
