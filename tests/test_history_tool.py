"""A world's history for a campaign: tools/world_history.py and its route.

The engine under it has its own tests in tests/worldengine. These hold what
Toon Anvil adds: the DM's own names for the realms, plain refusals, the same
history for the same asking, and a route that only the DM's side may call.

Then the panel: what the campaign remembers, how a kept line is known again,
few rows, and that none of it reaches a player. In the browser the engine is
not run: made_lines() stands in its place, so that a screen is not tested by
what the engine's numbers happen to give.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import tests.test_words as words
from tests._harness import LiveServer, serve, table
from tests.test_words import CAMPAIGN, Screens
import world_history

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
YEARS = 60


def young(case):
    """No old world behind the years: the engine then works 60 years and not 900."""
    got = mock.patch.object(world_history, "LEAST_WORKED", 1)
    got.start()
    case.addCleanup(got.stop)
    case.addCleanup(world_history._last.clear)


def node(body, **given):
    code = (f"const g = {json.dumps(given)}; const app = {json.dumps(APP.as_uri())}; const h = await import(app + '/core/world-history.js');\n"
            f"console.log(JSON.stringify(await (async () => {{ {body} }})() ?? null));")
    got = subprocess.run(["node", "--input-type=module", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=90)
    if got.returncode:
        raise AssertionError(got.stderr[-2000:])
    return json.loads(got.stdout.splitlines()[-1])


class TheTool(unittest.TestCase):
    def setUp(self):
        young(self)

    def test_the_same_asking_gives_the_same_history(self):
        one, two = world_history.make(7, YEARS), world_history.make(7, YEARS)
        self.assertEqual(one, two)
        self.assertEqual(one["faults"], 0)
        self.assertTrue(one["events"])
        self.assertNotEqual(one["check"], world_history.make(8, YEARS)["check"])

    def test_an_event_is_a_year_a_weight_a_kind_and_a_line(self):
        made = world_history.make(3, YEARS, small=True)
        self.assertEqual(made["left_out"], 0)
        for e in made["events"]:
            self.assertEqual(set(e), {"year", "at", "rank", "kind", "about", "subject", "other", "secret", "line", "causes"})
            self.assertIn(e["rank"], (1, 2, 3))
            self.assertIn(e["about"], ("war", "land", "house", "realm"))
            self.assertTrue(e["line"].strip())
        years = [e["year"] for e in made["events"]]
        self.assertEqual(years, sorted(years))
        self.assertLessEqual(years[-1] - years[0], YEARS)

    def test_the_small_things_are_left_out_unless_asked_for(self):
        big, every = world_history.make(3, YEARS), world_history.make(3, YEARS, small=True)
        self.assertEqual(len(big["events"]) + big["left_out"], len(every["events"]))
        self.assertTrue(all(e["rank"] <= 2 for e in big["events"]))
        self.assertTrue(any(e["rank"] == 3 for e in every["events"]))

    def test_the_dms_names_replace_the_made_up_ones_everywhere(self):
        plain = world_history.make(5, YEARS, small=True)
        names = ["Vale of Orr", "Kesh", "Low Marches", "Thane"]
        named = world_history.make(5, YEARS, names, small=True)
        self.assertEqual(named["realms"][:4], names)
        self.assertEqual(named["faults"], 0)               # a name is part of what chance is keyed on: another history
        told = " ".join(e["line"] + " " + " ".join(e["causes"]) for e in named["events"])
        for old in plain["realms"][:4]:
            self.assertIsNone(re.search(rf"\b{re.escape(old)}\b", told, re.I), old)
        self.assertIn("Kesh", told)

    def test_bad_askings_are_refused_in_a_plain_sentence(self):
        for args in ((-1,), (2 ** 31,), ("7",), (True,), (1.5,),
                     (1, 0), (1, world_history.MOST_YEARS + 1), (1, "300"), (1, None),
                     (1, YEARS, {"a": 1}), (1, YEARS, ["Kesh", "kesh"]), (1, YEARS, ["R2D2"]),
                     (1, YEARS, ["a:b"]), (1, YEARS, ["x" * 41]), (1, YEARS, ["Dune"]),
                     (1, YEARS, [3]), (1, YEARS, ["n"] * 9), (1, YEARS, [{"name": "x"}])):
            with self.subTest(args):
                with self.assertRaises(world_history.Refused) as caught:
                    world_history.make(*args)
                said = str(caught.exception)
                self.assertTrue(said and "Traceback" not in said and len(said) < 200, said)


class TheCommand(unittest.TestCase):
    def setUp(self):
        young(self)

    def said(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = world_history.main(["--years", str(YEARS), *args])
        return code, out.getvalue(), err.getvalue()

    def test_it_reads_a_land_of_the_dms_own(self):
        land = {"places": [{"id": "a", "name": "District 9", "power": None, "size": "small", "terrain": "forest", "coast": False}], "powers": [], "touch": []}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "land.json")
            path.write_text(json.dumps(land), encoding="utf-8")
            code, out, _err = self.said("--all", "--land", str(path))
            self.assertEqual(code, 0)
            self.assertIn("District 9", out)
            for bad, why in (("{", "cannot be read as a land"), ('{"places": []}', "needs one region at least")):
                path.write_text(bad, encoding="utf-8")
                code, _out, err = self.said("--land", str(path))
                self.assertEqual(code, 2)
                self.assertIn(why, err)
        self.assertEqual(self.said("--land", "no such file")[0], 2)


class AnOldWorld(unittest.TestCase):
    """These work the full 900 years, each seed once."""

    def test_more_years_change_nothing_of_those_that_were_there(self):
        short, long = world_history.make(2, 300, small=True), world_history.make(2, 400, small=True)
        self.assertEqual((min(e["at"] for e in short["events"]) > 600, max(e["at"] for e in short["events"]) <= 900), (True, True))
        # The same line on the same date, which the screen counts back from the last year.
        dated = lambda made: [({**e, "year": None}, e["year"] - made["years"]) for e in made["events"]]
        later = [x for x in dated(long) if x[0]["at"] > 600]
        self.assertEqual(dated(short), later)
        self.assertLess(len(later), len(long["events"]))
        self.assertTrue(all(1 <= e["year"] <= 300 for e in short["events"]))
        self.assertEqual(short["rules"], long["rules"])
        self.assertTrue(short["rules"])

    def test_only_the_old_blood_is_secret_and_no_two_lines_are_one(self):
        made = world_history.make(2, 900, small=True)
        self.assertEqual({e["kind"] for e in made["events"] if e["secret"]}, {"old blood returns"})
        self.assertTrue(all(e["secret"] for e in made["events"] if e["kind"] == "old blood returns"))
        which = [(e["at"], e["kind"], e["subject"], e["other"]) for e in made["events"]]
        self.assertEqual(len(which), len(set(which)), "a kept line is known by these four")

    def test_few_rows_at_first_sight(self):
        for seed in (1, 2, 3, 4):
            with self.subTest(seed):
                made = world_history.make(seed, 300)
                got = node("const f = h.folded(g.events); return [f.great, f.rest];", events=made["events"])
                great, rest = got
                self.assertLessEqual(len(great) + len(rest), 25)
                inside = [e for r in great + rest for e in (r.get("lines") or [r["line"]])]
                self.assertEqual(sorted(json.dumps(e) for e in inside), sorted(json.dumps(e) for e in made["events"]), "no line is lost")
                self.assertTrue(all(e["rank"] == 1 for r in great for e in (r.get("lines") or [r["line"]])))
                for rows in got:
                    first = [(r.get("lines") or [r["line"]])[0]["at"] for r in rows]
                    self.assertEqual(first, sorted(first))
                for r in great + rest:
                    self.assertNotRegex(r.get("words", ""), "undefined|other line|of one kind", "each kind has a name")


class Apart(unittest.TestCase):
    """The work in a process of its own."""

    def setUp(self):
        young(self)

    def test_it_is_the_same_history_with_any_name(self):
        names = ["\u00d6sel", "\u5c71", "Low Marches"]
        here = world_history.make(4, YEARS, names)
        world_history._last.clear()
        with mock.patch.object(world_history, "_work", side_effect=AssertionError("worked in the server")):
            self.assertEqual(world_history.make(4, YEARS, names, apart=True), here)

    def test_a_refusal_comes_over_as_one(self):
        with self.assertRaisesRegex(world_history.Refused, "already the name of another realm"):
            world_history.make(1, YEARS, ["Dune"], apart=True)

    def test_where_no_process_can_be_started_the_server_does_it(self):
        here = world_history.make(5, YEARS)
        for name in ("Popen", "no name"):
            world_history._last.clear()
            no = mock.patch.object(subprocess, "Popen", side_effect=OSError) if name == "Popen" else mock.patch.object(sys, "executable", "")
            with self.subTest(name), no:
                self.assertEqual(world_history.make(5, YEARS, apart=True), here)

    def started(self):
        made, real = [], world_history._start
        got = mock.patch.object(world_history, "_start", side_effect=lambda: made.append(real()) or made[-1])
        got.start()
        self.addCleanup(got.stop)
        return made

    def test_it_is_stopped_when_it_takes_too_long(self):
        made = self.started()
        with mock.patch.object(world_history, "LONGEST", 0.3), self.assertRaisesRegex(world_history.NotMade, "too long"):
            world_history.make(1, world_history.MOST_YEARS, apart=True)
        self.assertIsNotNone(made[0].poll())
        self.assertEqual(world_history.make(1, 5, apart=True)["years"], 5, "the next one is made")

    def test_one_that_dies_says_so_in_plain_words(self):
        made = self.started()
        threading.Timer(0.5, lambda: made[0].kill()).start()
        with self.assertRaisesRegex(world_history.NotMade, "ended too early") as caught:
            world_history.make(1, world_history.MOST_YEARS, apart=True)
        self.assertNotIn("Traceback", str(caught.exception))

    def test_an_answer_that_is_none_is_said_plainly_and_not_kept(self):
        # What it would do by itself: a number, nothing, or a list, each in good JSON; and an engine that breaks.
        for code, told in (("print(5)", "not an answer"), ("print('null')", "not an answer"), ("print('{}')", "not an answer"), ("print('[]')", "not an answer"),
                           ("print('{\"told\": 3}')", "not an answer"), ("raise SystemExit(7)", "Exit code of its process: 7")):
            stand_in = lambda: subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.readline(); " + code], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            with self.subTest(code), mock.patch.object(world_history, "_start", stand_in), contextlib.redirect_stderr(io.StringIO()) as window:
                with self.assertRaisesRegex(world_history.NotMade, "the window of the server says why"):
                    world_history.make(6, YEARS, apart=True)
                self.assertIn(told, window.getvalue())
                self.assertEqual(world_history._last, {})
        self.assertEqual(world_history.make(6, YEARS, apart=True)["years"], YEARS, "the same asking, and a process that is well")

    def test_what_went_wrong_in_it_stands_in_the_servers_window(self):
        code = ("import sys; sys.path[:0] = ['tools', '.']; import world_history as w; p = w._start(); p.stdin.write(b'[1]\\n'); p.stdin.flush(); "
                "p.stdout.read(); p.wait()")
        got = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertIn("TypeError: _work()", got.stderr)

    def test_it_ends_when_the_server_does(self):
        # The server is killed, so it can tidy nothing up. What its other half hears is that its stdin has closed.
        code = ("import sys, time; sys.path.insert(0, 'tools'); import world_history as w; p = w._start(); "
                "p.stdin.write(b'[1, 1600, []]\\n'); p.stdin.flush(); print(p.pid, flush=True); time.sleep(60)")
        server = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, stdout=subprocess.PIPE)
        pid = int(server.stdout.readline())
        self.assertTrue(_runs(pid))
        server.kill()
        server.wait()
        server.stdout.close()
        end = time.monotonic() + 5
        while _runs(pid) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertFalse(_runs(pid))


def _runs(pid):
    if sys.platform == "win32":
        said = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in said
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    state = Path(f"/proc/{pid}/stat")          # one that nobody has waited for is gone all the same
    try:
        return not (state.exists() and state.read_text().rpartition(")")[2].split()[0] == "Z")
    except OSError:
        return False


class TheRoute(LiveServer):
    PATH = "/api/world/history"

    def setUp(self):
        super().setUp()
        young(self)

    def test_the_phones_do_not_wait(self):
        self.sandbox.write_record("campaigns", "c", CAMPAIGN)
        got = []
        work = threading.Thread(target=lambda: got.append(self.post(self.PATH, {"seed": 1, "years": world_history.MOST_YEARS}, wait=120)))
        work.start()
        time.sleep(0.3)
        took = []
        while work.is_alive():
            began = time.perf_counter()
            self.assertEqual(self.get("/api/campaigns").status, 200)
            took.append(time.perf_counter() - began)
            time.sleep(0.02)
        self.assertEqual(got[0].status, 200)
        self.assertGreater(len(took), 20)
        self.assertLess(statistics.median(took), 0.05)

    def test_a_history_that_does_not_come_is_said_plainly(self):
        with mock.patch.object(world_history, "_work_apart", side_effect=world_history.NotMade("It took too long.")):
            res = self.post(self.PATH, {"years": YEARS})
        self.assertEqual((res.status, res.body), (503, {"error": "It took too long."}))

    def test_the_dm_gets_a_history(self):
        res = self.post(self.PATH, {"seed": 7, "years": YEARS})
        self.assertEqual(res.status, 200)
        self.assertEqual(res.body, world_history.make(7, YEARS))

    def test_names_may_come_as_one_line_with_commas_and_empty_ones_are_skipped(self):
        self.assertEqual(world_history.clean_names(" Kesh ,  Low   Marches,, \nThane"), ["Kesh", "Low Marches", "Thane"])
        self.assertEqual(world_history.clean_names(["", "  "]), [])
        self.assertEqual(world_history.clean_names(None), [])
        self.assertEqual(len(world_history.clean_names(list("abcdefgh"))), 8)

    def test_a_very_long_list_of_names_is_refused_at_once(self):
        letters = "abcdefghijklmnopqrstuvwxyz"
        names = [a + b + c + d for a in letters[:2] for b in letters for c in letters for d in letters]
        began = time.perf_counter()
        with self.assertRaisesRegex(world_history.Refused, "eight names at most"):
            world_history.clean_names(names)
        self.assertLess(time.perf_counter() - began, 0.5)

    def test_a_bad_asking_is_a_400_with_the_reason(self):
        for body in ({"seed": -1}, {"years": 99999}, {"seed": "x"}, {"realms": 7},
                     {"realms": ["Kesh", "Kesh"]}, {"years": None}):
            res = self.post(self.PATH, body)
            self.assertEqual(res.status, 400, body)
            self.assertTrue(res.body["error"], body)

    def test_a_body_that_is_no_object_is_refused_and_not_dropped(self):
        for raw in (b"[]", b"[1, 2]", b'"a string"', b"42", b"true", b"null", b"{", b""):
            res = self.post(self.PATH, raw=raw)
            self.assertFalse(res.dropped, raw)
            self.assertEqual(res.status, 400, raw)
        self.assertEqual(self.get("/api/health").status, 200)

    def test_a_player_and_a_stranger_are_turned_away(self):
        here = serve.Handler._is_local
        serve.Handler._is_local = lambda self: False
        try:
            dm = self.open_table()
            kim = self.join(dm["code"], "Kim")
            self.assertEqual(self.post(self.PATH, {"years": YEARS}).status, 401)
            self.assertEqual(self.post(self.PATH, {"years": YEARS}, token=kim["token"]).status, 403)
            self.assertEqual(self.post(self.PATH, {"years": YEARS}, token=dm["token"]).status, 200)
        finally:
            serve.Handler._is_local = here


class TheShell(unittest.TestCase):
    def test_the_offline_shell_names_the_panel(self):
        for name in ("modes/dm/worldhistory.js", "core/world-history.js", "core/world-land.js"):
            self.assertIn(f"'./{name}'", (ROOT / "app" / "sw.js").read_text(encoding="utf-8"))

    def test_the_panel_and_the_tool_agree_on_the_limits(self):
        js = (ROOT / "app" / "core" / "world-history.js").read_text(encoding="utf-8")
        self.assertIn(f"MOST_YEARS = {world_history.MOST_YEARS}", js)
        self.assertIn("MOST_SEED = 2 ** 31 - 1", js)
        self.assertEqual(world_history.MOST_SEED, 2 ** 31 - 1)
        self.assertIn(f"const OLD = {world_history.LEAST_WORKED};", (ROOT / "app" / "modes" / "dm" / "worldhistory.js").read_text(encoding="utf-8"))


ASKED = {"years": 300, "ends": 699, "seed": 7, "names": ["Kesh"], "rules": "r-1"}
MARK = {"at": 842, "kind": "old blood returns", "subject": "head:house:kesh:esk:3", "other": "", "seed": 7, "names": ["Kesh"],
        "line": "A child of the old blood was born.", "secret": True}
KEPT = {"id": "pg-kept", "campaignId": "c", "kind": "event", "name": "", "shown": True, "year": 641, "createdAt": "2026-12-20T10:00:00.000Z",
        "parts": [{"id": "pt", "text": MARK["line"], "who": "party"}], "fromHistory": MARK}


class WhatIsRemembered(unittest.TestCase):
    def test_what_nobody_can_read_is_as_if_it_was_never_asked(self):
        bad = [None, 3, [], {}, *({**ASKED, **x} for x in ({"years": 0}, {"years": 1601}, {"years": "300"}, {"ends": None}, {"ends": 1.5}, {"seed": -1},
                                                           {"names": "Kesh"}, {"names": [3]}, {"names": ["a"] * 9}))]
        got = node("return [h.askedOf({ worldHistory: g.good }), h.askedOf(null), ...g.bad.map((worldHistory) => h.askedOf({ worldHistory }))];", good=ASKED, bad=bad)
        self.assertEqual(got, [ASKED, *[None] * (len(bad) + 1)])

    def test_a_kept_line_is_known_by_what_it_is(self):
        line = {k: MARK[k] for k in ("at", "kind", "subject", "other", "line")} | {"year": 242, "secret": True}
        old = {k: v for k, v in KEPT.items() if k != "fromHistory"}
        cases = [KEPT, {**KEPT, "year": 3, "parts": [{"id": "pt", "text": "Mine now.", "who": "dm"}]}, {**KEPT, "fromHistory": {**MARK, "seed": 8}},
                 {**KEPT, "fromHistory": {**MARK, "names": []}}, {**KEPT, "fromHistory": {**MARK, "at": 841}}, old, {**old, "year": 640}]
        self.assertEqual(node("return g.pages.map((p) => Boolean(h.keptAs([p], g.line, g.made)));", pages=cases, line=line, made=ASKED),
                         [True, True, False, False, False, True, False])

    def test_a_number_of_towns_counts_towns(self):
        e = lambda at, kind, subject, rank=2: {"at": at, "rank": rank, "kind": kind, "subject": subject, "other": "", "line": "x"}
        lost = [e(1, "walls ruined", "a"), e(2, "walls ruined", "b"), e(3, "walls ruined", "c")]
        taken = [e(i, "taking", "ab"[i % 2], 1) for i in range(20)]
        words = node("return g.sets.map((s) => { const f = h.folded(s); return [...f.great, ...f.rest].map((r) => r.words); });", sets=[lost, [*lost, e(4, "walls ruined", "a")], taken])
        self.assertEqual(words, [["3 towns lost their walls"], ["4 buildings fell to ruin: walls"], ["20 times a town was taken"]])

    def test_the_engines_lines_are_not_the_dms_own_writing(self):
        mine = {**KEPT, "id": "pg-mine", "parts": [{"id": "pt", "text": "The bell of Kesh was cast by my own hand.", "who": "dm"}]}
        got = node("const v = await import(app + '/core/book-voice.js'); return g.sets.map((p) => v.whichBook({ id: 'c' }, p)?.letters ?? null);", sets=[[KEPT], [KEPT, mine]])
        self.assertEqual(got, [None, len(mine["parts"][0]["text"])], "one that the DM wrote anew is theirs again")

    def test_an_older_app_refuses_a_copy_that_has_it(self):
        got = node("""const t = await import(app + '/core/transfer.js');
          return Promise.all([{}, { worldHistory: g.asked }].map(async (more) => (await t.makeBackup({ queryEvents: async () => [],
            list: async (kind) => (kind === 'campaigns' ? [{ id: 'c', name: 'Salt', ...more }] : []) })).version));""", asked=ASKED)
        self.assertEqual(got, [1, 7])


class NoPlayer(Screens):
    def test_is_sent_a_trace_of_it(self):
        self.keep("campaigns", {**CAMPAIGN, "worldHistory": ASKED})
        self.keep("pages", KEPT)
        self.host()
        kim = self.seat("Kim", claim="kim")
        ways = ("/api/campaigns", "/api/campaigns/c", "/api/campaigns?own=*", "/api/pages", "/api/pages/pg-kept", "/api/pages?kind=event", "/api/pages?light=1")
        for path in ways:
            with self.subTest(path):
                raw = json.dumps(self.get(path, token=kim).body)
                self.assertIn("pg-kept" if "pages" in path else "Drowned Bell", raw)
                for word in ("worldHistory", "fromHistory", "r-1", "head:house", '"seed": 7, "names"'):
                    self.assertNotIn(word, raw)
        self.assertIn(MARK["line"], json.dumps(self.get("/api/pages/pg-kept", token=kim).body), "the line itself was shown")
        self.assertEqual(self.get("/api/campaigns/c", token=self.dm).body["worldHistory"], ASKED)
        self.assertEqual(self.get("/api/pages/pg-kept", token=self.dm).body["fromHistory"], MARK)
        self.assertNotIn("worldHistory", table.redact_campaign({**CAMPAIGN, "worldHistory": ASKED}, {"role": "player"}))


def made_lines(seed, years, names):
    """A history in the form of the engine's, with what a screen has to draw: many walls, a war, a secret, small things."""
    one = names[0] if names else "Amber"
    e = lambda at, rank, kind, about, subject, line, other="": {"at": at, "rank": rank, "kind": kind, "about": about, "subject": subject, "other": other,
                                                               "secret": kind == "old blood returns", "line": line, "causes": ["by chance"]}
    told = [*(e(610 + i, 2, "walls raised", "realm", f"{one} {i}", f"The town of {one} number {'i' * (i + 1)} raised walls.") for i in range(24)),
            e(700, 1, "war", "war", one, f"{one} went to war with Birch.", "Birch"), e(705, 1, "peace", "war", one, f"{one} and Birch made peace.", "Birch"),
            e(720, 2, "old blood returns", "house", "head:house:x:1", f"A child of the old blood was born to {one}."),
            e(730, 3, "market raised", "realm", one, f"{one} raised a market."), e(900, 2, "marriage", "house", "house:a", "House Esk and House Hale were joined.")]
    return {"told": told, "faults": 0, "check": "x", "realms": [one, "Birch"], "rules": "r-1"}


class ThePanel(Screens):
    """The made-up world. Without a region there is no other: a history of the DM's own is in tests/test_my_regions.py."""
    HERE = ".world-history-panel"

    def setUp(self):
        super().setUp()
        self.keep("campaigns", {**CAMPAIGN, "regions": [], "calendar": {"months": [{"name": "Thaw", "days": 20}, {"name": "Reaping", "days": 25}], "weekdays": ["Oneday"],
                                                         "moons": [], "start": {"year": 700, "month": 0, "date": 1}, "weekday": 0, "era": "", "festivals": []}})
        self.host()
        self.asked, self.more, self.hold, self.broken = [], [], {}, None
        got = mock.patch.object(world_history, "_work_apart", side_effect=lambda *a: self.worked(*a))
        got.start()
        self.addCleanup(got.stop)
        self.addCleanup(world_history._last.clear)
        world_history._last.clear()

    def worked(self, seed, years, names):
        self.asked.append((seed, years, names))
        if seed in self.hold:
            self.hold[seed].wait(20)
        if seed == self.broken:
            raise world_history.NotMade("It took too long.")
        made = made_lines(seed, years, names)
        return {**made, "told": sorted(made["told"] + self.more, key=lambda e: e["at"])}

    def story_page(self):
        return self.open("dm-story", role="dm", token=self.dm)

    def key(self, page, name):
        return page.locator(f"{self.HERE} [data-keep='worldhistory:{name}']")

    def kept(self):
        return [p for p in self.get("/api/pages?kind=event", token=self.dm).body if "fromHistory" in p]

    def test_made_kept_and_there_again_a_year_later(self):
        page = self.story_page()
        page.wait_for_timeout(400)
        self.assertEqual(self.asked, [], "nothing is worked for a campaign that never asked")
        self.assertEqual(page.locator(f"{self.HERE} ol").count(), 0)
        self.key(page, "realms").fill("Kesh")
        self.key(page, "seed").fill("7")
        self.key(page, "make").click()
        self.shows(page, "300 years of Kesh, Birch, from year 400 to 699.", self.HERE)
        self.came(lambda: self.disk("campaigns", "c")["worldHistory"], {"years": 300, "ends": 699, "seed": 7, "names": ["Kesh"], "rules": "r-1"})
        war = self.key(page, "keep:700:war:Kesh:Birch")
        war.focus()
        page.keyboard.press("Enter")
        self.until(page, "(s) => document.querySelector(s).innerText === 'Kept'", f"{self.HERE} [data-keep='worldhistory:keep:700:war:Kesh:Birch']")
        self.assertEqual(page.evaluate("() => document.activeElement.dataset.keep"), "worldhistory:keep:700:war:Kesh:Birch", "the keyboard stays where it was")
        (line,) = self.kept()
        self.assertEqual((line["year"], line["shown"], line["fromHistory"]["at"]), (499, False, 700))
        war.dispatch_event("click")                     # once more does nothing
        page.wait_for_timeout(300)
        self.assertEqual(len(self.kept()), 1)
        page.close()
        # A year of 45 days has gone by, and the page is opened anew.
        now = self.disk("campaigns", "c")
        self.assertEqual(self.put("/api/campaigns/c", {**now, "day": now["day"] + 45}, token=self.dm).status, 200)
        world_history._last.clear()
        self.asked.clear()
        page = self.story_page()
        self.shows(page, "300 years of Kesh, Birch, from year 400 to 699.", self.HERE)
        self.assertEqual([self.key(page, k).input_value() for k in ("years", "ends", "seed", "realms")], ["300", "699", "7", "Kesh"])
        self.assertEqual(self.key(page, "keep:700:war:Kesh:Birch").inner_text(), "Kept")
        self.assertIn("Year 499", page.locator(f"{self.HERE} li", has_text="went to war").inner_text())
        self.assertEqual(self.asked, [(7, 900, ["Kesh"])], "worked once")
        # Another number of years: the same lines on the same dates, and still kept.
        self.key(page, "years").fill("400")
        self.key(page, "make").click()
        self.shows(page, "400 years of Kesh, Birch, from year 300 to 699.", self.HERE)
        self.assertEqual(self.key(page, "keep:700:war:Kesh:Birch").inner_text(), "Kept")
        self.came(lambda: self.disk("campaigns", "c")["worldHistory"]["years"], 400)
        self.assertEqual(len(self.kept()), 1)
        self.assertEqual(page.crashed, [])

    def test_great_ones_first_and_what_comes_often_opens(self):
        page = self.story_page()
        self.key(page, "make").click()
        self.shows(page, "What else happened", self.HERE)
        rows = page.locator(f"{self.HERE} .world-history-rows > li").all_inner_texts()
        self.assertEqual(len(rows), 5)
        for row, want in zip(rows, ("went to war", "made peace", "24 towns raised walls, years 409 to 432", "Only for you", "were joined")):
            self.assertIn(want, row)
        fold = self.key(page, "fold:rest:raised")
        self.assertEqual(fold.get_attribute("aria-expanded"), "false")
        fold.focus()
        page.keyboard.press("Enter")
        self.until(page, "(s) => document.querySelectorAll(s).length === 24", f"{self.HERE} .world-history-fold ol > li")
        self.assertEqual(page.evaluate("() => [document.activeElement.dataset.keep, document.activeElement.ariaExpanded]"), ["worldhistory:fold:rest:raised", "true"])
        # Keeping one draws all of it anew, and the row stays open.
        self.key(page, "keep:611:walls raised:Amber 1:").click()
        self.shows(page, "1 kept", f"{self.HERE} .world-history-fold")
        self.assertEqual(page.locator(f"{self.HERE} .world-history-fold ol > li").count(), 24)
        # The small things: of this history, whatever is being typed by now.
        self.key(page, "seed").fill("99")
        self.key(page, "small").click()
        self.shows(page, "25 buildings were raised: walls, markets", self.HERE)
        self.assertEqual(len(self.asked), 1)
        self.key(page, "about:war").click()
        self.assertEqual(page.locator(f"{self.HERE} .world-history-rows > li").count(), 2)
        self.assertEqual(page.locator(f"{self.HERE} h3").all_inner_texts(), ["The great events"])
        self.key(page, "about:land").click()
        self.shows(page, "No line of that kind in these years.", self.HERE)
        self.assertEqual(page.crashed, [])

    def test_a_secret_asks_before_the_players_see_it(self):
        page = self.story_page()
        self.key(page, "make").click()
        self.key(page, "keep:720:old blood returns:head:house:x:1:").click()
        show = page.locator("[data-event] button[data-keep^='event:show:']")
        page.evaluate("() => { window.asked = []; window.confirm = (said) => { window.asked.push(said); return window.yes === true; }; }")
        asked = lambda: page.evaluate("() => window.asked")
        show.click()
        page.wait_for_timeout(300)
        self.assertIn("only for you", asked()[0])
        (line,) = self.kept()
        self.assertEqual((line["fromHistory"]["secret"], line["shown"]), (True, False))
        page.evaluate("() => { window.yes = true; }")
        show.click()
        self.came(lambda: self.kept()[0]["shown"], True)
        # In the World book it is asked too.
        page.locator("[data-event]").get_by_text("Change", exact=True).click()
        page.locator("[data-keep='book:shown:false']").click()
        self.came(lambda: self.kept()[0]["shown"], False)
        self.assertEqual(len(asked()), 2, "to hide it asks nothing")
        page.evaluate("() => { window.yes = false; }")
        page.locator("[data-keep='book:shown:true']").click()
        page.wait_for_timeout(300)
        self.assertEqual((len(asked()), self.kept()[0]["shown"]), (3, False))
        self.assertEqual(page.crashed, [])

    def test_no_road_shows_a_secret_without_asking(self):
        self.key(page := self.story_page(), "make").click()
        self.key(page, "keep:720:old blood returns:head:house:x:1:").click()
        page.evaluate("() => { window.asked = []; window.confirm = (said) => { window.asked.push(said); return window.yes === true; }; }")
        many = lambda: page.evaluate("() => window.asked.length")
        page.locator("[data-event]").get_by_text("Change", exact=True).click()
        page.locator(".book-pane").get_by_role("button", name="Reveal", exact=False).first.click()
        for n, press in enumerate((lambda: page.locator(".book-pane .reveal-choice").get_by_text("Reveal to everybody").click(),
                                   lambda: (page.locator(".book-pane [data-keep$=':hero:kim']").check(), page.locator(".book-pane .reveal-choice").get_by_text("Reveal to Kim").click())), 1):
            press()
            page.wait_for_timeout(300)
            self.assertEqual((many(), self.kept()[0]["shown"]), (n, False))
        # Ready for tonight is no showing. The list on the Stage is one.
        page.locator(".book-pane [data-keep$=':pin']").click()
        self.came(lambda: self.kept()[0]["parts"][0].get("tonight"), True)
        self.assertEqual(many(), 2)
        page.evaluate("() => { location.hash = 'dm-stage'; }")
        # It is open there, as it was left in the book.
        page.locator("[data-ready] .reveal-choice:visible").get_by_text("To everybody").first.click()
        page.wait_for_timeout(300)
        self.assertEqual((many(), self.kept()[0]["shown"]), (3, False))
        page.evaluate("() => { window.yes = true; }")
        page.locator("[data-ready] .reveal-choice:visible").get_by_text("To everybody").first.click()
        self.came(lambda: self.kept()[0]["shown"], True)
        self.assertEqual(many(), 4)
        self.assertEqual(page.crashed, [])

    def test_a_secret_part_is_asked_about_when_some_heroes_have_the_page(self):
        self.keep("pages", {**KEPT, "shown": ["kim"], "parts": [{"id": "pt", "text": MARK["line"], "who": "dm"}, {"id": "p2", "text": "A bell rang.", "who": "party"}]})
        page = self.story_page()
        page.evaluate("() => { window.asked = []; window.confirm = (said) => { window.asked.push(said); return false; }; }")
        page.locator("[data-event]").get_by_text("Change", exact=True).click()
        pick = page.locator(".book-pane select[aria-label='Who can read: Part 1']")
        pick.select_option("party")
        page.wait_for_timeout(300)
        self.assertEqual((page.evaluate("() => window.asked.length"), pick.input_value(), self.disk("pages", "pg-kept")["parts"][0]["who"]), (1, "dm", "dm"))

    def test_the_seed_is_none_that_a_player_is_sent(self):
        self.keep("campaigns", {**self.disk("campaigns", "c"), "seed": 4242})
        page = self.story_page()
        first = self.key(page, "seed").input_value()
        self.assertRegex(first, r"^\d+$")
        self.assertNotEqual(first, "4242")
        # An empty field is no seed that anybody could guess.
        self.key(page, "seed").fill("")
        self.key(page, "make").click()
        self.shows(page, "300 years of", self.HERE)
        self.came(lambda: str(self.disk("campaigns", "c")["worldHistory"]["seed"]), self.key(page, "seed").input_value())
        self.assertEqual(len({first, "4242", "0", "1", self.key(page, "seed").input_value()}), 5)

    def test_looking_at_another_campaign_meanwhile(self):
        c = {**self.disk("campaigns", "c"), "active": True}
        self.keep("campaigns", {**c, "worldHistory": {**ASKED, "names": [], "seed": 2}})
        self.keep("campaigns", {**c, "id": "d", "name": "Other", "active": False})

        def now(which):
            for i in ("c", "d"):
                self.assertEqual(self.put(f"/api/campaigns/{i}", {**self.disk("campaigns", i), "active": i == which}, token=self.dm).status, 200)
            self.until(page, "(s) => (document.querySelector(s).value === '') === %s" % ("false" if which == "c" else "true"), f"{self.HERE} [data-keep='worldhistory:ends']")
        def asked_and_looked_away(seed):
            self.asked.clear()
            self.hold[seed] = go = threading.Event()
            self.key(page, "seed").fill(str(seed))
            self.key(page, "make").click()
            self.came(lambda: [a[0] for a in self.asked], [seed])
            now("d")
            now("c")
            self.assertEqual(self.key(page, "seed").input_value(), str(seed), "what was asked for")
            self.assertEqual(self.key(page, "make").get_attribute("aria-disabled"), "true")
            go.set()

        page = self.story_page()
        self.shows(page, "300 years of", self.HERE)
        asked_and_looked_away(9)
        self.shows(page, "300 years of", self.HERE)
        self.came(lambda: self.disk("campaigns", "c")["worldHistory"]["seed"], 9)
        self.assertEqual([a[0] for a in self.asked], [9], "the old one is not brought back")
        now("d")
        now("c")
        self.shows(page, "300 years of", self.HERE)
        self.assertEqual(self.key(page, "seed").input_value(), "9", "the one that was remembered last")
        # And one that does not come: the one before it is there again.
        self.broken = 11
        asked_and_looked_away(11)
        self.shows(page, "300 years of", self.HERE)
        self.assertEqual(self.disk("campaigns", "c")["worldHistory"]["seed"], 9)
        self.assertEqual(page.crashed, [])

    def test_years_that_move_are_explained(self):
        page = self.story_page()
        self.key(page, "seed").fill("7")
        self.key(page, "make").click()
        self.key(page, "keep:700:war:Amber:Birch").click()
        self.shows(page, "Kept", self.HERE)
        self.assertNotIn("shorter one", page.inner_text(self.HERE))
        self.key(page, "years").fill("1000")
        self.key(page, "make").click()
        self.shows(page, "stands 100 years earlier here", self.HERE)
        self.shows(page, "It begins before year 1", self.HERE)
        war = page.locator(f"{self.HERE} li", has_text="went to war").inner_text()
        for words_ in ("Year 399", "On the timeline it is in year 499.", "Kept"):
            self.assertIn(words_, war)

    def test_the_last_later_keeps_the_keyboard(self):
        self.more = [{"at": 601 + i, "rank": 2, "kind": "sickness", "about": "land", "subject": f"p{i}", "other": "", "secret": False, "line": "A sickness.", "causes": []} for i in range(140)]
        page = self.story_page()
        self.key(page, "make").click()
        self.key(page, "fold:rest:sickness").click()
        on = lambda: page.evaluate("() => document.activeElement.dataset.keep")
        for want in ("worldhistory:more:rest:sickness", "worldhistory:keep:721:sickness:p120:"):
            self.key(page, "more:rest:sickness").focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(200)
            self.assertEqual(on(), want)

    def test_a_changed_engine_and_one_that_does_not_come_back_are_said(self):
        self.keep("campaigns", {**self.disk("campaigns", "c"), "worldHistory": {**ASKED, "rules": "r-0"}})
        page = self.story_page()
        self.shows(page, "The world engine has changed since you made this history", self.HERE)
        self.assertEqual(self.disk("campaigns", "c")["worldHistory"]["rules"], "r-0", "opening it writes nothing")
        page.close()
        world_history._last.clear()
        with mock.patch.object(world_history, "_work_apart", side_effect=world_history.NotMade("It took too long.")):
            page = self.story_page()
            self.shows(page, "Your history did not come back. It took too long.", self.HERE)
        self.key(page, "make").click()
        self.shows(page, "300 years of Kesh", self.HERE)
        self.came(lambda: self.disk("campaigns", "c")["worldHistory"]["rules"], "r-1")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
