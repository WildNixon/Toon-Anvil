"""The chart board: what a player's screen receives of it, and may not write.

The DM picks charts and says which the players see. A chart that would give
away a hidden clock, a faction nobody has met or a foe's hit points has to be
refused by the server: a phone with the network tab open reads whatever is
sent, whether or not the screen draws it.
"""
from __future__ import annotations

import json
import re
import unittest

from tests._harness import ROOT, LiveServer, table

KIM = {"id": "p-kim", "role": "player", "characterIds": ["kim-1"]}
DM = {"id": "p-dm", "role": "dm", "characterIds": []}
CHARTDATA = ROOT / "app" / "core" / "chartdata.js"


def entry(id_, metric="d20", **more):
    return {"id": id_, "metric": metric, "title": "", "form": "histogram",
            "who": "all", "range": "all", "shown": True, **more}


def campaign(*board):
    return {"id": "camp", "name": "Ashfall", "active": True, "day": 3, "seed": 7,
            "regions": [{"id": "r1", "name": "Coast"}],
            "factions": [{"id": "fac-wardens", "name": "Wardens", "public": True},
                         {"id": "fac-veiled-hand", "name": "Veiled Hand", "public": False}],
            "clocks": [{"id": "clk-harvest", "label": "Harvest", "public": True},
                       {"id": "clk-ritual", "label": "The ritual completes", "public": False}],
            "board": list(board)}


def sent(*board):
    """The ids of what a player gets."""
    return [e["id"] for e in table.redact_campaign(campaign(*board), KIM)["board"]]


class PlayerBoard(unittest.TestCase):
    def test_only_what_is_shown_goes_out(self):
        self.assertEqual(sent(entry("a"), entry("b", shown=False)), ["a"])
        # Shown is a yes, not anything that looks like one.
        self.assertEqual(sent(entry("a", shown="false"), entry("b", shown=1), entry("c", shown=None)), [])

    def test_unknown_and_dm_only_questions_never_go_out(self):
        for metric in ("spotlight", "foes", "nonsense", "", None, 7, ["d20"]):
            self.assertEqual(sent(entry("a", metric)), [], repr(metric))

    def test_every_player_safe_question_goes_out(self):
        for metric in table.PLAYER_METRICS:
            self.assertEqual(sent(entry("a", metric)), ["a"], metric)

    def test_a_hidden_clock_is_absent_however_it_is_named(self):
        self.assertEqual(sent(entry("ok", "clocks", who=["clk-harvest"])), ["ok"])
        for bad in (entry("a", "clocks", who=["clk-ritual"]),
                    entry("a", "clocks", who=["clk-harvest", "clk-ritual"]),
                    entry("a", "clocks", who=["clk-deleted"]),
                    entry("a", "d20", who=["clk-ritual"]),
                    entry("a", "clocks", title="THE RITUAL COMPLETES soon"),
                    entry("clk-ritual", "clocks")):
            self.assertEqual(sent(bad), [], bad)

    def test_a_secret_faction_is_absent_however_it_is_named(self):
        self.assertEqual(sent(entry("ok", "standings", who=["fac-wardens"])), ["ok"])
        for bad in (entry("a", "standings", who=["fac-veiled-hand"]),
                    entry("a", "standings", title="How the Veiled Hand sees us"),
                    entry("a", "coin", title="What the veiled hand took")):
            self.assertEqual(sent(bad), [], bad)

    def test_a_key_that_merely_holds_a_secret_word_still_goes_out(self):
        camp = campaign(entry("first-damage", "damage"))
        camp["clocks"].append({"id": "clk-9", "label": "Damage", "public": False})
        self.assertEqual([e["id"] for e in table.redact_campaign(camp, KIM)["board"]], ["first-damage"])

    def test_only_known_fields_travel(self):
        raw = entry("a", "damage", note="SECRET", foes={"x": "SECRET"}, form="<b>SECRET", range="SECRET", title={"t": "SECRET"})
        out = table.redact_campaign(campaign(raw), KIM)["board"][0]
        self.assertEqual(set(out), {"id", "metric", "title", "who", "range", "shown"})
        self.assertNotIn("SECRET", json.dumps(out))
        self.assertEqual((out["range"], out["title"]), ("all", ""))
        good = table.redact_campaign(campaign(entry("a", range="night:12", title="Dice", who=["kim-1"])), KIM)["board"][0]
        self.assertEqual(good, entry("a", range="night:12", title="Dice", who=["kim-1"]))

    def test_a_damaged_board_sends_nothing_and_breaks_nothing(self):
        for board in (None, "x", {"a": 1}, [None, 3, [], {}, {"shown": True}]):
            out = table.redact_campaign(dict(campaign(), board=board), KIM)
            self.assertEqual(out["board"], [], repr(board))
        for who in ([], [1], {"a": 1}, None, "kim-1", ["x" * 100], ["a b"]):
            self.assertEqual(sent(entry("a", who=who)), [], repr(who))
        self.assertEqual(sent(entry("a b"), entry(""), entry(5), entry("a\n")), [])

    def test_a_campaign_from_before_the_board_is_left_alone(self):
        old = campaign()
        del old["board"]
        self.assertNotIn("board", table.redact_campaign(old, KIM))

    def test_the_dm_and_solo_play_keep_the_whole_board(self):
        c = campaign(entry("a", "spotlight", shown=False), entry("b", "clocks", who=["clk-ritual"]))
        for viewer in (DM, None):
            self.assertEqual(table.redact_campaign(c, viewer)["board"], c["board"])


class TheTwoListsAgree(unittest.TestCase):
    def test_player_safe_is_the_same_in_both_languages(self):
        src = CHARTDATA.read_text(encoding="utf-8")
        body = src[src.index("export const METRICS = {"):]
        body = body[:body.index("\n};")]
        ids = re.findall(r"^  (\w+): \{$", body, re.M)
        flags = re.findall(r"^    .*\bplayerSafe: (true|false)", body, re.M)
        self.assertGreaterEqual(len(ids), 11, "the METRICS table has moved")
        self.assertEqual(len(ids), len(flags), "every question says whether players may see it")
        self.assertEqual({i for i, f in zip(ids, flags) if f == "true"}, table.PLAYER_METRICS)

    def test_the_subjects_with_secrets_are_the_same(self):
        src = CHARTDATA.read_text(encoding="utf-8")
        named = dict(re.findall(r"^  (\w+): \{\n(?:    .*\n)*?    .*subject: '(\w+)'", src, re.M))
        for metric, kind in table._BOARD_SUBJECT.items():
            self.assertEqual(named.get(metric), kind, metric)
        self.assertEqual({m for m, k in named.items() if k != "heroes"}, set(table._BOARD_SUBJECT))


class OverTheWire(LiveServer):
    """A real player seat, asking the real server."""

    def setUp(self):
        super().setUp()
        self.record = campaign(entry("open", "d20"), entry("kept", "damage", shown=False),
                               entry("mine", "spotlight"), entry("hidden", "clocks", who=["clk-ritual"]))
        self.sandbox.write_record("campaigns", "camp", self.record)
        opened = self.open_table()
        self.dm = opened["token"]
        self.kim = self.join(opened["code"], "Kim")["token"]

    def test_a_player_reads_only_the_shown_board_by_both_routes(self):
        one = self.get("/api/campaigns/camp", token=self.kim)
        many = self.get("/api/campaigns", token=self.kim)
        self.assertEqual((one.status, many.status), (200, 200))
        for record in (one.body, many.body[0]):
            self.assertEqual([e["id"] for e in record["board"]], ["open"])
            self.assertNotIn("ritual", json.dumps(record))
        self.assertEqual(len(self.get("/api/campaigns/camp", token=self.dm).body["board"]), 4)

    def test_a_player_cannot_write_the_board(self):
        mine = dict(self.record, board=[entry("kept", "damage")])
        self.assertEqual(self.put("/api/campaigns/camp", mine, token=self.kim).status, 403)
        self.assertNotEqual(self.put("/api/campaigns/other", mine, token=self.kim).status, 200)
        self.assertEqual(self.delete("/api/campaigns/camp", token=self.kim).status, 403)
        self.assertEqual(self.get("/api/campaigns/camp", token=self.dm).body["board"], self.record["board"])

    def test_what_the_dm_shows_reaches_the_player(self):
        mine = dict(self.record, board=[entry("kept", "damage")])
        self.assertEqual(self.put("/api/campaigns/camp", mine, token=self.dm).status, 200)
        got = self.get("/api/campaigns/camp", token=self.kim).body["board"]
        self.assertEqual([e["id"] for e in got], ["kept"])


if __name__ == "__main__":
    unittest.main()
