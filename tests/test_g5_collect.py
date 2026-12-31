"""The G5 collector (tools/g5_collect.mjs) against foundry-gym/contracts/G5-artifacts.md.

A gym lane judges the talks by what this command writes. So a fault of the app
has to reach it as wrong lines: never as a run that did not finish, and never as
right lines. Each test here breaks one thing in a scratch copy of the tree and
looks at what is written. What is right is the lane's to say, and nothing here
says it a second time.

No browser. The command starts the server itself, on folders of its own. The
copies play 40 scenes a line of the band in place of 10,000; the last test
plays them all.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tests._harness import ROOT

FILES = ("turns", "simple", "hands", "hand", "tokens", "replies", "band", "play", "routes", "posts", "opens", "ends")
LEAST = {"turns": 350, "simple": 36, "hands": 40, "hand": 24, "tokens": 60, "replies": 552, "band": 20, "play": 200, "routes": 184, "posts": 66, "opens": 30, "ends": 48}
SERVER = {"routes", "posts"}
ENGINE, HAND, TABLE, SERVE = "app/core/social.js", "app/core/scenes.js", "tools/table.py", "serve.py"
# What the contract says each word of G5_BREAK spoils. The other files are as in a sound run.
SPOILS = {"turn": {"turns", "hands"}, "token": {"tokens"}, "reply": {"replies"}, "band": {"band", "play"}, "leak": {"routes"}, "end": {"ends"}}

# One rule of the engine taken out: what to look for, what stands there then, and the files that must differ.
RULES = {
    "a standing objection adds nothing": ("standing(scene).length ? 2 : 0]", "standing(scene).length ? 0 : 0]", {"turns", "band"}),
    "pressing always gains 2": ("stance === 'pressing' && known ? 2 : 1", "stance === 'pressing' ? 2 : 1", {"turns", "band"}),
    "a token adds 1 from 3 on as well": ("interest: early ? 1 : 0", "interest: 1", {"turns"}),
    "both ways are counted against each other": (
        "mode: up === down ? 'flat' : up ? 'advantage' : 'disadvantage' }",
        "mode: ((n) => (n === 0 ? 'flat' : n > 0 ? 'advantage' : 'disadvantage'))((attitude === 'friendly') + !!move.help + list(move.lean?.up).length"
        " - (attitude === 'hostile') - list(move.lean?.down).length) }", {"turns"}),
    "added is left out": (" + (dice.added || 0)", "", {"turns"}),
    "a token is played twice": ("if (token && list(scene.turns).some((t) => t.token && t.token.id === token.id)) return 'token_spent';", "", {"turns"}),
    "a token that matched has a total": ("result: out.result, dc: out.dc, total: out.total,", "result: out.result, dc: out.dc, total: out.total ?? dice.total ?? null,", {"turns"}),
    "nobody knows what they said last": ("- (who.reply === move ? 10 : 0)", "", {"turns", "replies"}),
    "only the gates of the new speaker": ("of new Set([first, next.speaker])", "of new Set([next.speaker])", {"hands"}),
    "a claim caught adds 1": ("held((who.suspicion || 0) + 2, 0, 5) }));", "held((who.suspicion || 0) + 1, 0, 5) }));", {"hands"}),
    "a simple scene ends as any other": ("scene.simple ? (scene.interest >= 4 ? 4 : 1) : scene.interest;", "scene.interest;", {"ends"}),
    "a token has its kind's own tags only": ("own.includes(tag)\n    || rules.tags[tag].some((w) => words.has(w) || words.has(`${w}s`))", "own.includes(tag)", {"tokens"}),
    "four answers are never given": ("filter(([, m]) => possible(scene, m))", "filter(([k, m]) => possible(scene, m) && !['ask', 'test', 'stall', 'warn'].includes(k))", {"replies"}),
    "a talk is settled again": ("|| talks.some((t) => t.id === scene.id)) return record", ") return record", {"ends"}),
    "only the last talk is looked at": ("|| talks.some((t) => t.id === scene.id)) return record", "|| talks.at(-1)?.id === scene.id) return record", {"ends"}),
    "a late talk sets the feelings": ("const feelings = late ? {} : ", "const feelings = ", {"ends"}),
}

SEES = "\n_was = PLAYER_SEES['{0}']\nPLAYER_SEES['{0}'] = lambda r, p: (lambda out: {1})(_was(r, p))\n"
SAID = ("\n_was = redact_events\ndef redact_events(events, profile):\n    out = _was(events, profile)\n"
        "    if profile is not None and profile.get('role') == 'dm':\n        return out\n    {}\n")
BUMP = ("\n_was = bump\ndef bump(kind, rid=None, *more, unseen=False, **rest):\n"
        "    path = DATA / 'scenes' / f'{{rid}}.json'\n"
        "    state = json.loads(path.read_text(encoding='utf-8')).get('state') if kind == 'scenes' and path.exists() else None\n    {}\n"
        "    return _was(kind, rid, *more, unseen=unseen, **rest)\n")
# The same for the server, written after its last line, so that it holds whatever the server's own words are.
LOCKS = {
    "patience as a number": (TABLE, SEES.format("scenes", "{**out, 'patience': r.get('patience')} if isinstance(out, dict) and out is not r else out"), "routes"),
    "every field of a person but two": (TABLE, SEES.format("npcs", "{k: v for k, v in r.items() if k not in ('notes', 'ties')} if isinstance(out, dict) else out"), "routes"),
    "the campaign of a talk is not looked at": (TABLE, "\n_was = PLAYER_SEES['scenes']\nPLAYER_SEES['scenes'] = lambda r, p: _was(r, p) if p and p.get('role') == 'dm' else "
                                                "_was({**r, 'campaignId': read().get('campaignId')}, p)\n", "routes"),
    "a move is the DM's alone": (TABLE, SAID.format("return [e for e in out if e.get('type') != 'social_move']"), "routes"),
    "everybody has the DM's line of a turn": (TABLE, "\n_WORLD_ONLY = _WORLD_ONLY - {'social_turn'}\n", "routes"),
    "everybody has the whole end": (TABLE, SAID.format("return [e for e in out if e.get('type') != 'social_end'] + [e for e in events if e.get('type') == 'social_end']"), "routes"),
    "a person from elsewhere is the DM's alone": (TABLE, SEES.format("npcs", "out if p and p.get('role') == 'dm' or r.get('campaignId') == read().get('campaignId') else None"), "routes"),
    "a ready talk is said to be one": (SERVE, "\n_live_talk = lambda kind, rec: kind == 'scenes' and isinstance(rec, dict) and rec.get('state') in ('live', 'ready')\n", "routes"),
    "the end of a talk is said to be a page": (SERVE, BUMP.format("unseen = unseen or (kind == 'scenes' and state != 'live')"), "routes"),
    "the notice names another talk": (SERVE, BUMP.format("rid = 'scn-old-one' if kind == 'scenes' and not unseen else rid"), "routes"),
    "the server writes an end of its own": (SERVE, BUMP.format("state == 'done' and append_events([{'id': 'ev-own', 'ts': now_iso(), 'type': 'social_end', 'characterId': None, 'payload': {'sceneId': rid}}])"), "routes"),
    "a move for another's hero is taken": (TABLE, "\n_was = _refuse_social_move\ndef _refuse_social_move(ev, profile):\n    return _was(ev, profile and {**profile, 'characterIds': [ev.get('characterId')]})\n", "posts"),
    "a talk elsewhere takes a move": (TABLE, "\n_was = live_here\ndef refuse_talk(ev, _is=refuse_talk):\n    global live_here\n    live_here = lambda record, data=None: isinstance(record, dict) and record.get('state') == 'live'\n"
                                      "    try:\n        return _is(ev)\n    finally:\n        live_here = _was\n", "posts"),
    "nobody's talk is refused in its own words": (TABLE, "\n_was = may_write\ndef may_write(profile, kind, record_id, *more, **rest):\n    ok, why = _was(profile, kind, record_id, *more, **rest)\n"
                                                  "    return ok, why if ok or kind != 'scenes' or _read_by_id('scenes', record_id) else 'there is no such talk'\n", "posts"),
}


CUT = """import http.client
import socket
import struct

_was = http.client.HTTPConnection.connect


def _cut(conn):
    _was(conn)
    conn.sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0))


http.client.HTTPConnection.connect = _cut
"""


def scratch(into: Path, *, few: bool = True, server: bool = True) -> Path:
    """The parts of the tree the command reads. The books are linked, not copied.

    `few` plays 40 scenes a line of the band; without `server` the two files of
    the server have nothing but the word that it gave no answer.
    """
    for path in (ROOT / "app").rglob("*.js"):
        to = into / path.relative_to(ROOT)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, to)
    try:
        (into / "app" / "data").symlink_to(ROOT / "app" / "data", target_is_directory=True)
    except OSError:             # Windows asks for a right to make a link
        shutil.copytree(ROOT / "app" / "data", into / "app" / "data")
    (into / "tools").mkdir()
    for path in [*(ROOT / "tools").glob("*.py"), *(ROOT / "tools").glob("*.json"), ROOT / "tools" / "g5_collect.mjs"]:
        shutil.copy(path, into / "tools")
    for name in ("VERSION", "serve.py"):
        shutil.copy(ROOT / name, into)
    # A run asks a thousand things, each on a connection of its own, and Windows keeps the port of each for
    # minutes: some twenty runs use up all it has. One that is cut off gives its port back at once.
    change(into / "tools" / "g5_collect.py", "import http.client\n", CUT)
    if few:
        change(into / "tools" / "g5_collect.mjs", "const SCENES = 10000;", "const SCENES = 40;")
    if not server:
        put(into / "tools" / "g5_collect.py", "import sys\nsys.stdin.buffer.read()\nprint('{}')\n")
    return into


def put(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def change(path: Path, old: str, new: str) -> None:
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    if text.count(old) != 1:
        raise AssertionError(f"{path.name} has {text.count(old)} times: {old}")
    put(path, text.replace(old, new))


def add(path: Path, more: str) -> None:
    put(path, path.read_bytes().decode("utf-8") + more)


def collect(tree: Path, run: Path | None, **env) -> subprocess.CompletedProcess:
    whole = {k: v for k, v in os.environ.items() if k not in ("G5_BREAK", "GYM_RUN_DIR")}
    if run is not None:
        run.mkdir(parents=True, exist_ok=True)
        whole["GYM_RUN_DIR"] = str(run)
    return subprocess.run(["node", str(tree / "tools" / "g5_collect.mjs")], cwd=tree, env={**whole, **env},
                          capture_output=True, text=True, encoding="utf-8", timeout=240)


def told(row: dict) -> dict:
    """A line without what no two servers say alike: the hour, the run, the folder, the port and the code of the table.
    And the date a copy was kept on, for two runs with midnight between them. A campaign's day is a number, and stays."""
    if not isinstance(row.get("raw"), str):
        return row
    return {**row, "raw": re.sub(r'"(at|run|updatedAt|createdAt|time|ts|ms|uptime\w*|started\w*|savedAt|dataDir|code)": ?("[^"]*"|[\d.]+)|"day": ?"\d{4}-\d\d-\d\d"|"addresses": ?\[[^]]*]', "", row["raw"])}


def read(run: Path) -> dict:
    return {n: [json.loads(line) for line in (run / f"{n}.jsonl").read_text(encoding="utf-8").splitlines()] for n in FILES}


def differs(a: dict, b: dict) -> set:
    return {n for n in FILES if [told(r) for r in a[n]] != [told(r) for r in b[n]]}


class Collector(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.top = Path(tempfile.mkdtemp(prefix="toon-anvil-g5c-test-"))
        cls.addClassCleanup(shutil.rmtree, cls.top, True)
        cls.sound = cls.run_of("sound")
        cls.quick = {**cls.sound, **{n: [] for n in SERVER}}

    @classmethod
    def run_of(cls, name: str, *changes, server: bool = True, few: bool = True, **env) -> dict:
        """What a copy with these changes writes. `changes`: (path, old, new), or (path, more) after its last line."""
        at = cls.top / re.sub(r"\W+", "-", name)
        tree = scratch(at / "tree", few=few, server=server)
        for path, *what in changes:
            (change if len(what) == 2 else add)(tree / path, *what)
        got = collect(tree, at / "run", **env)
        if got.returncode != 0:
            raise AssertionError(f"{name}: the command ended with {got.returncode}: {got.stderr[-600:]}")
        out = read(at / "run")
        if [len(out[n]) for n in FILES] != [len(cls.sound[n]) if hasattr(cls, "sound") else len(out[n]) for n in FILES]:
            raise AssertionError(f"{name}: not every line was written")
        return out if server else {**out, **{n: [] for n in SERVER}}

    def test_a_sound_run_has_every_line_and_no_error_of_the_app(self):
        for name, least in LEAST.items():
            rows = self.sound[name]
            self.assertGreaterEqual(len(rows), least, name)
            self.assertEqual([r for r in rows if "app_error" in r][:1], [], name)
            self.assertEqual(len({r.get("id", i) for i, r in enumerate(rows)}), len(rows), name)
        note = json.loads((self.top / "sound" / "run" / "g5-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((note["contract"], note["break"]), ("G5", None))
        self.assertEqual(note["version"], (ROOT / "VERSION").read_text(encoding="utf-8").strip())
        self.assertEqual(note["rows"], {f"{n}.jsonl": len(self.sound[n]) for n in FILES})
        self.assertEqual({p.name for p in (self.top / "sound" / "run").iterdir()}, {*(f"{n}.jsonl" for n in FILES), "g5-manifest.json"})

    def test_it_refuses_a_word_it_does_not_know_and_a_run_with_no_folder(self):
        tree = scratch(self.top / "refuses")
        run = self.top / "refuses-run"
        got = collect(tree, run, G5_BREAK="everything")
        self.assertNotEqual(got.returncode, 0)
        self.assertIn("everything", got.stderr)
        self.assertEqual(list(run.iterdir()), [])
        self.assertNotEqual(collect(tree, None).returncode, 0)

    def test_two_runs_say_the_same_and_each_word_spoils_its_own_files(self):
        with ThreadPoolExecutor(3) as hands:
            jobs = {word: hands.submit(self.run_of, f"word {word}", G5_BREAK=word) for word in SPOILS}
            again = hands.submit(self.run_of, "again")
            self.assertEqual(differs(self.sound, again.result()), set())
            for word, files in SPOILS.items():
                with self.subTest(word):
                    self.assertEqual(differs(self.sound, jobs[word].result()), files)

    def test_midnight_between_two_runs_is_no_difference(self):
        kept = [r for r in self.sound["routes"] if r["path"] == "/api/copies" and '"day"' in (r["raw"] or "")]
        self.assertTrue(kept, "the copies are listed by their date")
        for row in kept:
            later = re.sub(r'("day": ?)"\d{4}-\d\d-\d\d"', r'\1"2031-01-01"', row["raw"])
            self.assertNotEqual(later, row["raw"])
            self.assertEqual(told({**row, "raw": later}), told(row))
        self.assertNotEqual(told({"raw": '{"day": 3}'}), told({"raw": '{"day": 4}'}))

    def test_a_rule_taken_out_of_the_engine_is_seen(self):
        with ThreadPoolExecutor(3) as hands:
            jobs = {name: hands.submit(self.run_of, name, (ENGINE, old, new), server=False) for name, (old, new, _) in RULES.items()}
            for name, (_, _, files) in RULES.items():
                with self.subTest(name):
                    self.assertLessEqual(files, differs(self.quick, jobs[name].result()))

    def test_a_secret_that_was_used_is_seen_in_the_hand(self):
        path = ROOT / HAND
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count("export function handOf("), 1)
        got = self.run_of("used", (HAND, "export function handOf(", "export const handOf = (x) => handOfAll({ ...x, events: (x.events || []).filter((e) => e.type !== 'secret_used') });\nfunction handOfAll("), server=False)
        self.assertEqual(differs(self.quick, got), {"hand"})

    def test_a_function_that_throws_is_a_line_with_its_error(self):
        got = self.run_of("throws", (ENGINE, "export function playTurn(scene, move, dice, rules) {", "export function playTurn(scene, move, dice, rules) {\n  throw new Error('no turns today');"), server=False)
        self.assertEqual(len(got["turns"]), len(self.sound["turns"]))
        for row in got["turns"]:
            self.assertIn("no turns today", row["app_error"])
            self.assertEqual({row["out"], row["after"]}, {None})
        self.assertEqual(differs(self.quick, got) - {"turns"}, {"simple", "hands", "tokens", "play"})

    def test_a_server_that_cannot_be_loaded_is_an_error_of_the_app(self):
        got = self.run_of("no server", (SERVE, "\nraise RuntimeError('no server today')\n"))
        for name in SERVER:
            self.assertEqual({r["status"] for r in got[name]}, {None}, name)
            self.assertTrue(all("no server today" in r["app_error"] for r in got[name]), name)
        self.assertEqual(differs(self.sound, got), SERVER)

    def test_a_lock_taken_off_the_server_is_seen(self):
        with ThreadPoolExecutor(3) as hands:
            jobs = {name: hands.submit(self.run_of, name, (path, more)) for name, (path, more, _) in LOCKS.items()}
            for name, (_, _, file) in LOCKS.items():
                with self.subTest(name):
                    got = jobs[name].result()
                    self.assertEqual([r["app_error"] for r in got[file] if "app_error" in r][:1], [])
                    self.assertEqual(differs(self.sound, got), {file})

    def test_no_secret_of_a_line_is_in_what_the_reader_was_sent(self):
        """The words a line calls a secret must be ones the case really holds, or the lane looks for nothing."""
        for row in self.sound["routes"]:
            if row["reader"] == "dm":
                self.assertEqual(row["secrets"], [])
                continue
            self.assertTrue(row["secrets"], row["id"])
            self.assertEqual([s for s in row["secrets"] if s in row["raw"]], [], f"{row['id']} {row['reader']} {row['path']}")
        everything = json.dumps([[r["records"], r["deleted"], r["posted"], r["told"]] for r in self.sound["routes"]], ensure_ascii=False)
        self.assertEqual([s for s in {s for r in self.sound["routes"] for s in r["secrets"]} if json.dumps(s, ensure_ascii=False)[1:-1] not in everything], [])

    def test_the_whole_run_plays_ten_thousand_scenes_a_line(self):
        got = self.run_of("whole", server=False, few=False)
        self.assertEqual([(r["n"], len(r["ends"])) for r in got["band"]], [(10000, 10000)] * 20)
        bars = json.loads((ROOT / "sim" / "social-bars.json").read_text(encoding="utf-8"))
        for r in got["band"]:
            share = 100 * sum(e in "45" for e in r["ends"]) / r["n"]
            exact = bars["exact"][f"{r['party']}-{r['level']}"]["token" if r["token"] else r["policy"]]
            self.assertLessEqual(abs(share - exact), bars["distance"], r["id"])


if __name__ == "__main__":
    unittest.main()
