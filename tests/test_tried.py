"""tools/tried.py: what an evening left behind, in numbers and times, and no name.

The made-up lines are shaped as the app writes them. The last class plays a
short evening in browsers and holds the tool to what the app really wrote.

Run: python3 -m unittest tests.test_tried
"""
from __future__ import annotations

import contextlib
import io
import json
import re
import socket
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import tests.test_checks_desk as desk
import tests.test_scene_screens as scenes
import tests.test_v37_crew as crew
import tests.test_words as words
from tests import doors
from tests._harness import LiveServer, ROOT, serve
import tried

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

N1, N2 = "s-one", "s-two"
NEXT = iter(range(10 ** 6))


def at(minute, second=0, hour=19, day=27):
    return f"2026-12-{day}T{hour:02d}:{minute:02d}:{second:02d}.000Z"


def ev(kind, ts, hero=None, night=N1, fight=None, id=None, **payload):       # noqa: A002
    return {"id": id or f"KEPTID-{next(NEXT)}", "ts": ts, "type": kind, "characterId": hero, "sessionId": night,
            "fightId": fight, "campaignId": "KEPTCAMP", "summary": "KEPTSUMMARY", "payload": payload}


def phone_roll(mid, ts, scene="t1", **more):
    return ev("social_move", ts, "KEPTann", id=mid, sceneId=scene, approach="appeal", total=None, dice=[9, 4], say="KEPTSAY", **more)


def real_dice(mid, ts, total=14, scene="t1"):
    return ev("social_move", ts, "KEPTbo", id=mid, sceneId=scene, approach="appeal", total=total, dice=None)


def turn(n, ts, scene="t1", total=17, **more):
    return ev("social_turn", ts, sceneId=scene, n=n, npcId="KEPTNPC", result="win", dc=15, total=total, **more)


def talk(rid="t1", turns=(), night=N1, **more):
    return {"id": rid, "title": "KEPTTITLE", "state": "done", "sessionId": night, "liveAt": at(0), "simple": False,
            "turns": [{"n": n, "heroId": "KEPTann", "approach": "appeal", "result": "win", "moveId": m} for n, m in turns],
            "heard": [], "people": {"KEPTNPC": {"name": "KEPTNAME"}}, "end": {"how": "stopped", "deal": 0, "id": "no"}, **more}


def page_of(lines, scenes=(), drawer=(), night=N1, **more):
    return tried.as_text(tried.tried(list(lines), list(scenes), list(drawer), night, **more))


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="toon-anvil-test-")
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"
        self.data.mkdir()

    def log(self, lines, name="events.jsonl"):
        (self.data / name).write_text("".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines), encoding="utf-8")

    def record(self, kind, rec):
        (self.data / kind).mkdir(exist_ok=True)
        (self.data / kind / f"{rec['id']}.json").write_text(json.dumps(rec), encoding="utf-8")

    def run_it(self, *more):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tried.main(["--data", str(self.data), *more])
        return code, out.getvalue(), err.getvalue()


class Nights(Folder):
    def test_the_last_night_is_the_servers(self):
        self.log([ev("roll", at(1)), ev("roll", at(5), night=None), ev("roll", at(2, day=28, hour=1), night=N1), ev("roll", at(3, day=28), night=N2)])
        lines, bad = tried.read_lines(self.data)
        nights = tried.nights(lines)
        self.assertEqual(([n["sessionId"] for n in nights], [len(n["lines"]) for n in nights], bad), ([N1, N2], [2, 1], 0))
        code, out, _ = self.run_it("--nights")
        self.assertEqual((code, len(re.findall(r"^s-", out, re.M))), (0, 2))
        code, out, _ = self.run_it()
        self.assertIn("What was tried on 28 December 2026", out)
        self.assertEqual(self.run_it("--night", "s-none")[0], 1)

    def test_a_log_with_no_night_says_so_and_writes_nothing(self):
        self.log([ev("roll", at(1), night=None)])
        code, out, err = self.run_it()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("No night is marked in the log. Open a table and play first.", err)
        self.assertFalse((self.data / "tried").exists())

    def test_a_night_over_two_log_files_is_one(self):
        moves = [phone_roll("m1", at(1)), turn(1, at(1, 20))]
        self.log(moves, "events-20261227-200000.jsonl")
        # The last line of the old file was sent once more: its answer was lost.
        self.log([moves[-1], phone_roll("m2", at(2)), turn(2, at(2, 40))])
        lines, _ = tried.read_lines(self.data)
        self.assertEqual([p.name for p in tried.log_files(self.data)], ["events-20261227-200000.jsonl", "events.jsonl"])
        self.assertEqual([len(n["lines"]) for n in tried.nights(lines)], [4])
        got, = tried.talks_of(lines, [talk(turns=[(1, "m1"), (2, "m2")])], N1)
        self.assertEqual((got["turns"], got["wait_mid"], got["wait_long"]), (2, 30, 40))

    def test_two_nights_of_one_date_are_two_files(self):
        self.log([ev("roll", at(1, hour=10)), ev("roll", at(1, hour=15), night=N2)])
        for night in (N1, N2, N2):
            self.assertEqual(self.run_it("--night", night)[0], 0)
        self.assertEqual(len(list((self.data / "tried").iterdir())), 2)


class Talks(unittest.TestCase):
    def one(self, lines, **more):
        got, = tried.talks_of(lines, [talk(**more)], N1)
        return got

    def test_turns_and_what_was_taken_back(self):
        lines = [turn(1, at(1)), turn(2, at(2)), turn(3, at(3)), turn(3, at(4), back=True), turn(3, at(5))]
        got = self.one(lines, turns=[(1, None), (2, None), (3, None)])
        self.assertEqual((got["turns"], got["back"]), (3, 1))
        self.assertIn("3 turns, 1 taken back", page_of(lines, [talk(turns=[(1, None), (2, None), (3, None)])]))

    def test_a_push_of_a_clock_is_no_turn(self):
        rec = talk(turns=[(1, None)])
        rec["turns"].append({"n": 2, "hand": {"interest": 1}})
        got, = tried.talks_of([turn(1, at(1)), turn(2, at(2))], [rec], N1)
        self.assertEqual((got["turns"], got["typed_by_dm"], got["by_hand"]), (1, 1, 1))

    def test_a_phone_roll_has_no_total_and_is_not_a_change(self):
        lines = [phone_roll("m1", at(1)), turn(1, at(1, 5), total=17)]
        got = self.one(lines, turns=[(1, "m1")])
        self.assertEqual((got["from_phone"], got["rolled_there"], got["real_dice"], got["typed_by_dm"]), (1, 1, 0, 0))
        page = page_of(lines, [talk(turns=[(1, "m1")])])
        self.assertNotIn("changed", page[:page.index(tried.UNSEEN)])
        self.assertIn("a total you changed", page[page.index(tried.UNSEEN):])

    def test_real_dice_are_told_from_a_phone_roll(self):
        got = self.one([real_dice("m1", at(1)), turn(1, at(2)), phone_roll("m2", at(3)), turn(2, at(4)), turn(3, at(5))],
                       turns=[(1, "m1"), (2, "m2"), (3, None)])
        self.assertEqual((got["real_dice"], got["rolled_there"], got["typed_by_dm"]), (1, 1, 1))

    def test_a_turn_taken_back_and_played_again_waits_once(self):
        got = self.one([phone_roll("m1", at(1)), turn(2, at(2)), turn(2, at(3), back=True), turn(2, at(4))], turns=[(2, "m1")])
        self.assertEqual((got["wait_mid"], got["wait_long"], got["wait_untold"]), (180, 180, 0))

    def test_a_phone_clock_a_minute_ahead(self):
        lines = [phone_roll("m1", at(5)), turn(1, at(4)), phone_roll("m2", at(6)), turn(2, at(6, 10)),
                 phone_roll("m3", at(7)), turn(3, at(7, 40)), phone_roll("m4", at(8)), turn(4, at(8, 20))]
        turns = [(1, "m1"), (2, "m2"), (3, "m3"), (4, "m4"), (5, "gone")]
        got = self.one(lines, turns=turns)
        self.assertEqual((got["wait_mid"], got["wait_long"], got["wait_untold"]), (20, 40, 2))
        page = page_of(lines, [talk(turns=turns)])
        self.assertIn("about 20 seconds", page)
        self.assertIn("2 could not be told", page)
        self.assertNotRegex(page, r"-\d")

    def test_a_changed_mind_is_not_called_put_aside(self):
        rec = talk(heard=[{"id": "a", "what": "passed"}, {"id": "b", "what": "passed"}, {"id": "c", "what": "done"}])
        page = page_of([turn(1, at(1))], [rec])
        self.assertIn("2 moves were not used", page)
        self.assertNotIn("put aside", page[:page.index(tried.UNSEEN)])

    def test_how_it_ended(self):
        for end, simple, want in (({"how": "stopped", "deal": 0}, False, "You ended it, at step 1 of 6"),
                                  ({"how": "over", "deal": 4}, True, "It ran its course, at step 5 of 6"),
                                  (None, False, "How it ended could not be told"), ({"how": "KEPTHOW", "deal": 9}, False, "How it ended could not be told")):
            page = page_of([turn(1, at(1))], [talk(end=end, simple=simple)])
            self.assertIn(want, page)
            self.assertEqual("One roll decided it" in page, simple)

    def test_they_stand_in_the_order_they_were_played(self):
        """The files are named by chance, and "Talk 1" is the first of the evening."""
        def order(*recs):
            lines = [turn(1, at(50), scene="a-late"), turn(1, at(5), scene="z-first"), turn(2, at(6), scene="z-first"),
                     *(turn(n, at(20 + n), scene="m-older") for n in (1, 2, 3))]
            return [t["turns"] for t in tried.talks_of(lines, recs, N1)]
        late, first = talk("a-late", [(1, None)], liveAt=at(49)), talk("z-first", [(1, None), (2, None)], liveAt=at(4))
        three = [(1, None), (2, None), (3, None)]
        self.assertEqual(order(late, first), [2, 1])
        # Gone on with from another night: it stands where tonight took it up.
        self.assertEqual(order(late, talk("m-older", three, night=N2, liveAt=at(1, day=20)), first), [2, 3, 1])
        self.assertEqual(order(late, talk("m-older", three, liveAt="KEPT"), first), [2, 3, 1])
        self.assertEqual(order(talk("b-untold", [(n, None) for n in range(4)], liveAt=None), late, first), [2, 1, 4])

    def test_a_talk_of_another_night_is_not_told(self):
        self.assertEqual(tried.talks_of([turn(1, at(1), scene="t2", night=N2)], [talk("t2", night=N2), talk("t3", night=None)], N1), [])
        # One gone on with tonight has the night it began in, or tonight's lines.
        self.assertEqual(len(tried.talks_of([turn(1, at(1), scene="t2")], [talk("t2", night=N2)], N1)), 1)


class Fights(unittest.TestCase):
    def fight(self, *lines, fid="f1"):
        begun = [ev("encounter_start", at(0), fight=fid, combatants=5)]
        return tried.fights_of([*begun, *lines, ev("encounter_end", at(24), fight=fid, outcome="won", rounds=4)], N1)

    def test_a_fight_from_its_start_to_its_end(self):
        got, = self.fight()
        self.assertEqual((got["rounds"], got["minutes"], got["outcome"]), (4, 24, "won"))
        page = page_of([ev("encounter_start", at(0), fight="f1"), ev("encounter_end", at(24), fight="f1", outcome="KEPTOUT", rounds="KEPTROUNDS")])
        self.assertIn("How it ended could not be told", page)

    def test_one_that_was_not_ended_is_still_a_fight(self):
        got, = tried.fights_of([ev("encounter_start", at(0), fight="f1"), ev("roll", at(3), fight="f1")], N1)
        self.assertEqual((got["rounds"], got["minutes"], got["outcome"]), (None, None, None))

    def test_saves_by_phone_and_by_real_dice(self):
        a, b, c = (ev("save_rolled", at(i + 1), h, fight="f1", call=k, total=12, by=by, who="KEPTWHO")
                   for i, (h, k, by) in enumerate((("ann", "s1", "player"), ("bo", "s1", "hand"), ("ann", "s2", "player"))))
        other = ev("save_rolled", at(4), "ann", fight="f2", call="s9", total=2, by="hand")
        again = dict(b, id="KEPTAGAIN")
        got = self.fight(a, b, again, c)[0]
        self.assertEqual((got["asked"], got["saves"], got["rolled_there"], got["real_dice"]), (2, 3, 2, 1))
        got = tried.fights_of([ev("encounter_start", at(0), fight="f1"), a, other], N1)
        self.assertEqual([g["saves"] for g in got], [1, 1])

    def test_a_reaction_is_counted_in_its_fight(self):
        got = tried.fights_of([ev("encounter_start", at(0), fight="f1"), ev("reaction_called", at(1), "ann", fight="f1", who="KEPT"),
                               ev("encounter_start", at(5), fight="f2"), ev("reaction_called", at(6), "ann", fight="f2")], N1)
        self.assertEqual([g["reactions"] for g in got], [1, 1])

    def test_a_cast_taken_back_is_not_a_cast(self):
        got, = self.fight(ev("spell_cast", at(1), "ann", fight="f1", spell="KEPTSPELL", act="x1"), ev("spell_cast", at(2), "ann", fight="f1", act="x2"),
                          ev("journal", at(3), "ann", fight="f1", back="x1"), ev("journal", at(3), "bo", fight="f1", back="x2"))
        self.assertEqual(got["casts"], 1)

    def test_hits_that_waited_and_what_landed(self):
        parts = [{"amount": 7, "type": "slashing"}]
        got, = self.fight(ev("attack", at(1), "ann", fight="f1", weapon="KEPTSWORD", total=19, hit=None, parts=parts),
                          ev("attack", at(2), "ann", fight="f1", total=3, hit=False, target=None),
                          ev("attack", at(2), "bo", fight="f1", total=15, hit=True, target="KEPTOGRE", parts=parts),
                          ev("spell_cast", at(3), "bo", fight="f1", spell="KEPT", hits=[{"total": None, "parts": parts}] * 3),
                          ev("spell_cast", at(3), "bo", fight="f1", act="z", hits=[{"total": None, "parts": parts}] * 3),
                          ev("journal", at(4), "bo", fight="f1", back="z"),
                          ev("damage_dealt", at(5), "ann", fight="f1", amount=7, target="KEPTOGRE", via="stage"),
                          ev("damage_dealt", at(5), None, fight="f1", amount=4, via="stage"),
                          ev("damage_dealt", at(6), "ann", fight="f1", amount=9))
        # A swing with a target of its own waits on nobody's screen; the last line is a player's own word.
        self.assertEqual((got["hits"], got["spell_hits"], got["landed"], got["landed_for"]), (1, 3, 2, 1))


class Healing(unittest.TestCase):
    def test_who_healed_whom_is_told_in_numbers(self):
        lines = [ev("healed", at(1), "ann", target="KEPTANN", amount=8, **{"from": "KEPTBO", "with": "Cure Wounds"}),
                 ev("healed", at(2), "bo", target="KEPTBO", amount=5, **{"with": "Potion"}), ev("healed", at(3), "bo", amount=3, via="dm"),
                 ev("healed", at(3), "bo", amount="KEPTMANY"), ev("healed", at(4), "ann", night=N2, amount=50)]
        self.assertEqual(tried.healing_of(lines, N1), {"times": 3, "points": 16, "for_another": 1, "by_dm": 1, "others": 0})
        self.assertIn("Healing: 3 times, 16 hit points", page_of(lines))
        self.assertIsNone(tried.healing_of(lines[4:], N1))

    def test_a_foes_hit_points_are_no_heros_healing(self):
        foe = ev("healed", at(1), target="KEPTOGRE", amount=30, via="stage")
        page = page_of([foe])
        self.assertIn("- The app saw no hero healed, but for a rest.", page)
        self.assertIn("- Hit points you gave to a foe or somebody without a sheet: 1 time.", page)
        self.assertNotIn("30 hit points", page)
        page = page_of([foe, ev("healed", at(2), "bo", amount=3, via="dm")])
        self.assertIn("- Healing: 1 time, 3 hit points. 0 from one hero to another, 1 by your own Heal button.", page)
        self.assertIn("without a sheet: 1 time.", page)


class Loot(unittest.TestCase):
    def test_one_thing_held_by_two_is_one(self):
        lines = [ev("item_known", at(1), h, was="KEPTWAS", item="KEPTITEM") for h in ("ann", "bo")]
        lines += [ev("item_known", at(2), "bo", was="KEPTWAS", item="KEPTOTHER")]
        drawer = [{"id": "a", "state": "veiled", "thing": {"name": "KEPT"}}, {"id": "b", "state": "known"}, {"id": "c", "state": "KEPT"}]
        self.assertEqual(tried.loot_of(lines, drawer, N1), {"said": 2, "still_veiled": 1})
        page = page_of(lines[:2], drawer=drawer)
        self.assertIn("1 was said", page)
        self.assertIn("not yet said: 1 (all nights)", page)


class Checks(unittest.TestCase):
    def call(self, cid, *heroes, ts=at(1), **more):
        return [ev("check_called", ts, h, id=f"{cid}.{h}", call=cid, **{"skill": "stealth", "dc": None, "said": False, "group": False, **more}) for h in heroes]

    def answer(self, cid, hero, ts, by="player", n=0, **more):
        return ev("check_answered", ts, hero, call=cid, by=by, n=n, total=14, **more)

    def test_none_says_so(self):
        self.assertIsNone(tried.checks_of([ev("roll", at(1), label="Stealth")], N1))
        self.assertIn("none went to a phone", page_of([ev("roll", at(1))]))

    def test_a_check_is_counted_by_its_call(self):
        lines = self.call("c-1", "ann", "bo", "cy")
        got = tried.checks_of(lines, N1)
        self.assertEqual((got["checks"], got["asked"], got["answered"]), (1, 3, 0))

    def test_who_answered_and_how(self):
        lines = [*self.call("c-1", "ann", "bo", "cy"), self.answer("c-1", "ann", at(1, 10)), self.answer("c-1", "ann", at(1, 50), n=1, **{"with": "KEPTWITH"}),
                 self.answer("c-1", "bo", at(1, 30), "hand"), self.answer("c-1", "cy", at(2), "dm"),
                 *self.call("c-2", "ann", ts=at(5), said=True, group=True), self.answer("c-9", "ann", at(6)),
                 *self.call("c-3", "ann", ts=at(7), night=N2)]
        got = tried.checks_of(lines, N1)
        self.assertEqual(got, {"checks": 2, "told": 1, "group": 1, "asked": 4, "answered": 3, "rolled_there": 1, "real_dice": 1, "typed_by_dm": 1,
                               "again": 1, "wait_mid": 20, "wait_long": 30, "wait_untold": 0})
        page = page_of(lines)
        for want in ("Checks asked of the phones: 2", "The DC was told in 1", "As a group: 1", "3 of 4 answers came", "1 rolled there", "1 with real dice", "1 typed by you",
                     "a second try: 1"):
            self.assertIn(want, page)


class ThePage(Folder):
    def full(self):
        parts = [{"amount": 7, "type": "KEPTTYPE"}]
        self.log([ev("session_start", at(0), title="KEPT"), phone_roll("KEPTm1", at(1)), turn(1, at(1, 30), note="KEPT"), ev("encounter_start", at(3), fight="KEPTF"),
                  ev("save_rolled", at(4), "KEPTann", fight="KEPTF", call="KEPTC", by="KEPTBY", who="KEPTWHO"),
                  ev("attack", at(5), "KEPTann", fight="KEPTF", weapon="KEPT", total=12, hit=None, parts=parts),
                  ev("healed", at(6), "KEPTann", amount=4, target="KEPT", **{"from": "KEPT", "with": "KEPT"}),
                  ev("check_called", at(7), "KEPTann", id="KEPTCALL.KEPTann", call="KEPTCALL", tool="KEPTTOOL", said=True, dc=15, group=True),
                  ev("check_answered", at(8), "KEPTann", call="KEPTCALL", by="KEPTBY", n=0, total=9), ev("item_known", at(9), "KEPTann", was="KEPT", item="KEPT"),
                  ev("KEPTTYPE", at(9, 30)), ev("encounter_end", at(10), fight="KEPTF", rounds=2, outcome="lost"),
                  '{"type": "roll", "KEPTBROKEN', "[]", ev("session_end", at(34, hour=21))])
        self.record("scenes", talk(turns=[(1, "KEPTm1")], id="t1"))
        self.record("drawer", {"id": "mk-1", "state": "veiled", "thing": {"name": "KEPTTHING"}})
        (self.data / "scenes" / "t-broken.json").write_text('{"id": "KEPTBROKEN"', encoding="utf-8")
        (self.data / "drawer" / "list.json").write_text('["KEPT"]', encoding="utf-8")

    def test_no_name_is_in_it(self):
        self.full()
        code, out, err = self.run_it()
        self.assertEqual((code, err), (0, ""))
        file, = (self.data / "tried").iterdir()
        text = file.read_text(encoding="utf-8")
        self.assertRegex(file.name, r"^2026-12-2[678]\.md$")
        self.assertIn(text, out)
        self.assertGreater(len(text), 600)
        for said in (text, out, file.name):
            self.assertNotIn("KEPT", said)
            self.assertNotIn(N1, said)
        self.assertRegex(text, r"^# What was tried on 2\d December 2026, \d\d:00 to \d\d:34 \(2 hours 34 minutes\)\n")
        self.assertIn("This page has numbers and times only, and no name.", text)

    def test_what_cannot_be_read_is_counted_and_not_shown(self):
        self.full()
        _, out, _ = self.run_it()
        self.assertIn("2 lines of the log could not be read", out)
        self.assertIn("2 files could not be read", out)
        self.assertNotIn("KEPT", out)

    def test_nothing_is_sent_and_nothing_else_is_written(self):
        self.full()
        before = {p: p.read_bytes() for p in self.data.rglob("*") if p.is_file()}
        with mock.patch.object(socket, "socket", side_effect=AssertionError("a connection")):
            self.assertEqual(self.run_it()[0], 0)
        after = {p: p.read_bytes() for p in self.data.rglob("*") if p.is_file()}
        self.assertEqual({p: after[p] for p in before}, before)
        self.assertEqual([p.parent.name for p in after if p not in before], ["tried"])

    def test_odd_records_do_not_stop_it(self):
        self.log([ev("roll", "yesterday"), ev("roll", None), ev("roll", at(1)), {"type": "social_turn", "sessionId": N1, "payload": "x"}, {"sessionId": N1},
                  {"type": ["x"], "sessionId": N1, "id": {}}, ev("check_called", at(2), call=["x"]), ev("save_rolled", at(2), fight={"a": 1}, call={}),
                  ev("spell_cast", at(2), fight="f", hits="x", act=[]), ev("healed", at(2), amount=True), ev("item_known", at(3), was=[], item={})])
        for turns in ("x", [1, None, {"n": [], "approach": "appeal", "moveId": {}}]):
            self.record("scenes", {"id": "t1", "sessionId": N1, "turns": turns, "heard": "x", "end": "x", "liveAt": 5})
            code, out, _ = self.run_it()
            self.assertEqual(code, 0)
            self.assertIn("This page has numbers", out)


class AnEvening(crew.Fight):
    """docs/PLAYTEST.md, played short: the DM and two phones, and then what the tool makes of it."""

    CLERIC = {"classes": [{"class": "cleric", "subclass": None, "level": 5}], "spells": {"known": [], "prepared": ["cure-wounds"]},
              "abilities": {"str": 10, "dex": 12, "con": 14, "int": 10, "wis": 16, "cha": 10}}

    def setUp(self):
        super().setUp()
        self.keep("npcs", scenes.OLD_TOM)
        self.keep("scenes", scenes.TALK)
        self.keep("characters", {**self.disk("characters", "ann"), **self.CLERIC})

    def host(self, started=True):
        self.dm = self.post("/api/table/open", {"name": "DM", "campaignId": "c"}).body
        self.dm, self.code = self.dm["token"], self.dm["code"]
        self.post("/api/table/start", {}, token=self.dm)

    def talk(self, dm, ann):
        dm.click(".talk-panel > summary")
        self.press(dm, "Open it", ".talk-panel")
        self.press(dm, "Open it", ".talk-ask")
        self.shows(ann, "A talk: The toll at the bridge", ".talk-card")
        scenes.speak(ann, "Appeal")
        self.press(ann, "Roll and send", ".talk-card")
        dm.wait_for_selector("[data-talk-move]")
        self.press(dm, "Use it", "[data-talk-move]")
        self.shows(ann, "The DM used it.", ".talk-card")
        self.press(dm, "End the talk")
        self.press(dm, "End it", ".talk-end")
        self.came(lambda: self.disk("scenes", scenes.TALK["id"])["state"], "done")

    def thing(self):
        dm = self.open("dm-world", role="dm", token=self.dm)
        dm.get_by_role("tab", name="The drawer").click()
        dm.select_option("main select[aria-label='What it is']", "ring")
        dm.select_option("main select[aria-label='What it does']", "ward-1")
        dm.select_option("main select[aria-label='Its quirk']", "hums")
        self.press(dm, "Put it in the drawer")
        dm.wait_for_selector(".drawer-thing")
        dm.locator(".drawer-thing select").select_option(label="Ann Ashdown")
        self.press(dm, "Give veiled", ".drawer-thing")
        dm.fill(".action-sheet input", "Scratched grey band")
        self.press(dm, "Give it as this", ".action-sheet")
        self.shows(dm, "Out in the world (1)", "main")
        if not dm.locator("details[data-keep='fold:drawer-out']").evaluate("(n) => n.open"):
            dm.click("summary:has-text('Out in the world')")
        self.press(dm, "Say what it is", ".drawer-thing")
        self.came(lambda: len(self.story("item_known")), 1)

    def check(self, dm, ann, kim):
        dm.click(f"{desk.FOLD} > summary")
        dm.select_option(desk.WHAT, "s:stealth")
        dm.fill(desk.DC, "12")
        self.press(dm, "Ask their phones", desk.FOLD)
        self.shows(ann, "The DM asks")
        ann.click("button:text-matches('^Roll it')")
        kim.wait_for_selector("[data-keep^='check-total:']")
        kim.fill("[data-keep^='check-total:']", "14")
        kim.keyboard.press("Enter")
        self.came(lambda: len(self.story("check_answered")), 2)
        self.press(dm, "Finish the check", desk.FOLD)
        self.came(lambda: len(self.story("check_closed")) > 0, True)

    def test_the_script_is_playable_as_it_is_written(self):
        """Steps 2 and 4.2 of the script, pressed in its order."""
        self.keep("characters", {**self.disk("characters", "ann"), "background": "acolyte"})      # Insight, and Religion
        dm = self.dm_page = self.desk()
        ann, kim = self.open("now", token=self.ann), self.open("now", token=self.kim)
        dm.click(".talk-panel > summary")
        self.press(dm, "Open it", ".talk-panel")
        self.press(dm, "Open it", ".talk-ask")
        self.shows(ann, "A talk: The toll at the bridge", ".talk-card")
        ann.click(".talk-card [data-keep='talk:more']")
        ann.click(".action-sheet summary:text-is('I prepared for this')")
        ann.fill("[data-keep^='talk:prep:']", "I asked the ferryman")
        self.press(ann, "Send it to the DM", ".action-sheet")
        self.press(dm, "Allow it", "[data-talk-move]")
        self.shows(ann, "The DM allowed it", ".action-sheet")
        ann.click(".action-sheet .sheet-act")
        self.shows(ann, "What you prepared: allowed", ".talk-card")
        scenes.speak(ann, "Appeal")
        ann.click(".talk-card summary:text-is('Play something')")
        ann.click(".talk-hand button:has-text('I asked the ferryman')")
        ann.click(".talk-card summary:text-is('Rolled real dice?')")
        ann.fill("[data-keep^='talk:total:']", "17")
        self.press(ann, "Send my total", ".talk-card")
        self.press(dm, "Use it", "[data-talk-move]")
        self.shows(ann, "The DM used it.", ".talk-card")
        self.assertEqual(self.disk("scenes", scenes.TALK["id"])["turns"][-1]["token"]["text"], "I asked the ferryman")

        ann.click("#modes [data-place='hero']")
        doors.hero_page(ann, "checks")
        doors.check_page(ann, "Tools")
        ann.click(".help-out")
        ann.wait_for_selector(".action-sheet select")
        ann.select_option(".action-sheet select", label="Religion")
        ann.locator(".action-sheet .give-one:has-text('Kim Ironhand') input").check()
        self.press(ann, "Give it", ".action-sheet")
        self.came(lambda: "Help" in json.dumps(self.disk("characters", "kim").get("effects")), True)
        dm.click(f"{desk.FOLD} > summary")
        dm.select_option(desk.WHAT, "s:religion")
        dm.fill(desk.DC, "12")
        dm.click(f"{desk.FOLD} [aria-label='Who tries'] button:text-is('Ann Ashdown')")
        self.press(dm, "Ask their phones", desk.FOLD)
        self.shows(kim, "with advantage", ".check-ask")
        kim.click("button:text-matches('^Roll it')")
        self.came(lambda: len(self.story("check_answered")), 1)
        self.assertEqual({ln["characterId"] for ln in self.story("check_called")}, {"kim"})
        self.assertEqual((dm.crashed, ann.crashed, kim.crashed), ([], [], []))

    def test_what_it_counts_is_what_was_played(self):
        dm = self.dm_page = self.desk()
        ann, kim = self.open("now", token=self.ann), self.open("now", token=self.kim)
        self.talk(dm, ann)
        self.thing()
        self.check(dm, ann, kim)

        self.fight(dm, ("Ogre", 1))
        ann.wait_for_selector(".react-bar")          # it is Kim's turn
        ann.click(".react-bar button:text-is('Reaction!')")
        self.press(dm, "They react", ".react-call")
        ann.evaluate(scenes.FALLS, 0.99)
        # Dice are drawn in blocks. A 1 left over in the block at hand would be no hit.
        ann.evaluate("async () => { const { defaultRng } = await import('/core/rng.js'); for (let i = 0; i < 256; i += 1) defaultRng.float(); }")
        ann.click("#modes [data-place='hero']")
        doors.hero_page(ann, "attacks")
        ann.locator("main button.attack").first.click()
        ann.click(".action-sheet .f-main")
        dm.wait_for_selector(".hit-call.is-waiting")
        ann.click(".rc-damage .act:text-is('Roll the damage')")
        dm.click(".hit-call button:has-text('Ogre')")
        self.came(lambda: len(self.story("damage_dealt")), 1)
        self.press(dm, "Call for a save")
        self.press(dm, "Every hero and ally", ".call-form")
        dm.fill("[data-keep^='call:dc']", "15")
        dm.fill("[data-keep^='call:damage']", "10")
        dm.click(".call-form button:text-matches('^Ask')")
        # On the scene: for a tenth of a second it is a card at the foot, and that one goes with what is in it.
        kim.click(".scene [data-keep^='save-total:']")
        kim.keyboard.type("3")
        kim.click(".scene .save-hand button:text-is('Send')")
        ann.click(".card-up button:text-matches('^Roll it')")
        self.came(lambda: len(self.story("save_rolled")), 2)
        self.shows(dm, "Apply to 2", ".call-open")
        dm.click(crew.APPLY)
        self.came(lambda: self.hp("kim"), 18)
        self.press(ann, "Good", ".card-up:has-text('Word is going round')")     # what the talk set going
        self.press(ann, "Later", ".card-up:has-text('New in your pack')")       # it lies on the doors at the foot
        doors.hero_page(ann, "spells")
        doors.spell_card(ann, "Cure Wounds")
        ann.click(".action-sheet .f-ways button:has-text('Level 1')")
        ann.click(".action-sheet .f-main")
        ann.locator(".action-sheet .give-one:has-text('Kim Ironhand') input").check()
        self.press(ann, "Heal", ".action-sheet")
        self.came(lambda: len(self.story("healed")), 1)
        self.press(dm, "Clear")
        self.came(lambda: len(self.story("encounter_end")), 1)

        data = self.sandbox.data
        lines, bad = tried.read_lines(data)
        night, = tried.nights(lines)
        found = tried.tried(lines, tried.read_kind(data / "scenes")[0], tried.read_kind(data / "drawer")[0], night["sessionId"])
        talk, = found["talks"]
        self.assertEqual((bad, talk["turns"], talk["from_phone"], talk["rolled_there"], talk["how"], talk["wait_untold"]), (0, 1, 1, 1, "stopped", 0))
        self.assertIsNotNone(talk["deal"])
        self.assertIsNotNone(talk["minutes"])
        self.assertEqual(found["loot"], {"said": 1, "still_veiled": 0})
        c = found["checks"]
        self.assertEqual([c[k] for k in ("checks", "asked", "answered", "rolled_there", "real_dice", "typed_by_dm")], [1, 2, 2, 1, 1, 0])
        fight, = found["fights"]
        self.assertEqual({k: fight[k] for k in ("asked", "saves", "rolled_there", "real_dice", "reactions", "casts", "hits", "spell_hits", "landed", "landed_for", "outcome")},
                         {"asked": 1, "saves": 2, "rolled_there": 1, "real_dice": 1, "reactions": 1, "casts": 1, "hits": 1, "spell_hits": 0,
                          "landed": 1, "landed_for": 1, "outcome": "ended"})
        self.assertEqual((found["healing"]["times"], found["healing"]["for_another"], found["healing"]["by_dm"]), (1, 1, 0))
        page = tried.as_text(found)
        for name in ("Ann", "Kim", "Tom", "toll", "grey band", "Ogre", "Longsword", night["sessionId"]):
            self.assertNotIn(name.lower(), page.lower())
        self.assertEqual((dm.crashed, ann.crashed, kim.crashed), ([], [], []))


class NotServed(LiveServer):
    def test_tried_is_no_kind(self):
        self.assertNotIn("tried", serve.KINDS)

    def test_no_road_gives_the_page(self):
        folder = self.sandbox.data / "tried"
        folder.mkdir()
        (folder / "2026-12-27.md").write_text("COUNTED", encoding="utf-8")
        (folder / "2026-12-27.json").write_text('{"id": "2026-12-27", "x": "COUNTED"}', encoding="utf-8")
        dm = self.open_table()
        ann = self.join(dm["code"], "Ann")
        for token in (ann["token"], dm["token"], None):
            for path in ("/api/tried", "/api/tried/2026-12-27", "/api/tried/2026-12-27.md", "/data/tried/2026-12-27.md", "/../data/tried/2026-12-27.md",
                         "/%2e%2e/data/tried/2026-12-27.md", "/tried/2026-12-27.md", "/api/backup", "/api/copies", "/api/events"):
                res = self.get(path, token=token)
                self.assertNotIn(b"COUNTED", res.raw, path)
                if "tried" in path:
                    self.assertIn(res.status, (400, 403, 404), path)

        # The page stands in the sandbox, so the static road is asked for what lies beside data/ here.
        for path in ("/VERSION", "/tools/tried.py", "/../tools/tried.py"):
            res = self.get(path)
            self.assertTrue(res.status in (400, 403, 404) or b"<!doctype html" in res.raw[:200].lower(), path)

    def test_the_zip_has_none_of_it(self):
        out = subprocess.run(["git", "archive", "--format=zip", "--worktree-attributes", "HEAD"], cwd=ROOT, capture_output=True)
        if out.returncode:
            self.skipTest("not a git checkout")
        names = zipfile.ZipFile(io.BytesIO(out.stdout)).namelist()
        self.assertIn("tools/table.py", names)
        self.assertEqual([n for n in names if re.search(r"playtest|tried|cue_trial", n, re.I)], [])
        self.assertEqual(sum(n.endswith(".bat") for n in names), 3)


if __name__ == "__main__":
    unittest.main()
