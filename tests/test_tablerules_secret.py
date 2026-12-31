"""What a player is sent of the rules a table plays by, before any screen writes one.

The rules players are shown are in the campaign (`tableRules`), the DM's own in
a record of the kind `rules-dm`, and the counts of shown trackers in one of the
kind `rule-counts`; both have the campaign's id. Asked by hand, as somebody with
the network tab open would. For each refusal the same is done by somebody who
may, and it goes through.
"""
from __future__ import annotations

import copy
import json
import re
import unittest
from unittest import mock

from tests._harness import ROOT, LiveServer, serve, table

BOOK = [
    {"id": "flanking", "name": "Flanking", "kind": "variant", "hooks": ["roll:attack:melee"], "book": {"on": False},
     "settings": [{"key": "gives", "kind": "choice", "options": [{"v": "adv"}, {"v": "plus2"}]}]},
    {"id": "minions", "name": "Minions", "kind": "variant",
     "settings": [{"key": "count", "kind": "number", "least": 1, "most": 20}, {"key": "worth", "kind": "number", "dm": True}]},
    {"id": "dread", "name": "Dread", "kind": "tracker", "whose": "dm", "steps": [{"from": 3, "says": "The lamps go blue"}]},
]
STRESS = {"id": "own-k3x9", "family": "tracks", "name": "Stress", "kind": "tracker", "says": "It mounts.", "onSays": "It counts.",
          "offSays": "It is kept.", "scope": "hero", "hooks": ["dm:turn"], "also": ["ALSOWORD"], "needs": ["own-q7ra"], "note": "PLANTED",
          "source": {"from": "book", "file": "FILENAME.pdf", "page": 417417417417},
          "settings": [{"key": "most", "kind": "number", "says": "How far", "least": 1, "most": 10, "carried": "press", "tell": "PLANTED"},
                       {"key": "hush", "kind": "number", "says": "HUSHWORD", "dm": True}],
          "rules": [{"type": "check_bonus", "value": -1, "dm": "PLANTED"}],
          "steps": [{"from": 5, "says": "Shaken", "rules": [{"type": "check_bonus", "value": -2}], "note": "PLANTED"},
                    {"from": 9, "says": "NOTREACHED"}]}
HUNT = {"id": "own-q7ra", "family": "tracks", "name": "The Marsh Hunts", "kind": "tracker", "whose": "dm", "says": "Something follows them.",
        "steps": [{"from": 4, "says": "It has their scent"}], "hooks": ["dm:day"]}
RULES = {"v": 1, "seen": 3, "planted": "PLANTED",
         "set": {"flanking": {"on": True, "settings": {"gives": "plus2", "planted": "PLANTED"}, "planted": "PLANTED"},
                 "minions": {"on": True, "settings": {"count": 4, "worth": 777123}},
                 "unheard-of": {"on": True}, "own-k3x9": {"on": True, "settings": {"most": 8, "hush": 777456}, "only": None, "not": ["bo", {"PLANTED": 1}]}},
         "own": [STRESS]}
DMS = {"id": "camp", "hidden": {"set": {"own-q7ra": {"on": True}, "dread": {"on": True}}, "own": [HUNT]},
       "counts": {"own-q7ra": {"table": 4}}, "log": [{"id": "own-q7ra", "to": {"on": True}}],
       "sets": [{"name": "Winter table"}], "wait": {"minions": {"fightId": "f-1", "to": {"on": False}}}}
COUNTS = {"id": "camp", "counts": {"own-k3x9": {"heroes": {"kim": 6, "bo": 2, "x y": 3}, "table": "PLANTED", "note": "PLANTED"},
                                   "own-q7ra": {"table": 4}}, "note": "PLANTED"}
SECRETS = ("own-q7ra", "Marsh", "follows them", "their scent", "dread", "Dread", "Winter table",
           "PLANTED", "FILENAME", "417417417417", "ALSOWORD", "HUSHWORD", "NOTREACHED", "777123", "777456", "unheard-of")
KIM = {"id": "p-kim", "role": "player", "characterIds": ["kim"]}
FIXED = {"ability_set": {"ability": "str", "value": 19}, "ability_increase": {"add": {"str": 2}}, "spell_dc": {"value": 1},
         "hp_max": {"value": 5}, "hp_bonus": {"value": 5}, "ability_substitution": {"replace": "wis", "with": "con", "scope": ["save_dc"]}}


def line(n, kind, rule, **more):
    return {"id": f"L{n}", "ts": f"2026-12-26T10:00:{n:02}.000Z", "type": kind, "campaignId": "camp",
            "payload": {"rule": rule, **more}}


class Ruled(LiveServer):
    """A DM and Kim at an open table that has shown rules, and secret ones."""

    def setUp(self):
        super().setUp()
        book = self.sandbox.dir / "table-rules.json"
        book.write_text(json.dumps({"rules": BOOK}), encoding="utf-8")
        patch = mock.patch.object(table, "RULE_BOOK", book, create=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.sandbox.write_record("characters", "kim", {"id": "kim", "name": "Kim"})
        self.sandbox.write_record("characters", "bo", {"id": "bo", "name": "Bo"})
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "tableRules": RULES})
        self.sandbox.write_record("rules-dm", "camp", DMS)
        self.sandbox.write_record("rule-counts", "camp", COUNTS)
        got = table.open_table("DM", "camp", "Camp")
        self.dm = got["token"]
        seat = self.join(got["code"], "Kim")
        table.set_owner(seat["profile"]["id"], "kim")
        self.kim = seat["token"]

    def readers(self):
        return (("Kim", self.kim, ""), ("no seat", None, ""), ("a wrong seat", "nonsense", ""), ("a look as Kim", self.dm, "as=kim"))

    def rules(self, token=None):
        return self.get("/api/campaigns/camp", token=token or self.kim).body.get("tableRules")

    def fetched(self, token, more=""):
        """Everything a seat can ask for: (path, answer)."""
        paths = [f"/api/{k}{tail}" for k in sorted(serve.KINDS) for tail in ("", "?light=1", "?whole=1", "/camp", "/kim", "/nobody")]
        paths += ["/api/events", "/api/events?limit=0", "/api/events?limit=1", "/api/events?own=*", "/api/events?cursor=", "/api/table",
                  "/api/events?type=rule_changed,rule_step,rule_roll", "/api/changes?since=0", "/api/health", "/api/copies", "/api/library", "/api/shelf"]
        for path in paths:
            yield path, self.get(path + (("&" if "?" in path else "?") + more if more else ""), token=token)

    def write(self, *lines, token=None):
        return self.post("/api/events", list(lines), token=token or self.dm)

    def heard(self, act, token):
        since = self.get("/api/changes?since=0", token=token).body["rev"]
        res = act()
        self.assertEqual(res.status, 200, res.raw)
        return [(c["kind"], c["id"]) for c in self.get(f"/api/changes?since={since}", token=token).body["changes"]]


class WhatASeatIsSent(Ruled):
    def test_nothing_says_that_there_is_a_secret_rule(self):
        self.write(line(1, "rule_changed", "own-q7ra", on=True, summary="The Marsh Hunts"), line(2, "rule_step", "own-q7ra", to=4),
                   line(3, "rule_roll", "own-q7ra", total=9), {**line(4, "roll", None), "rule": "own-q7ra"},
                   line(5, "rule_step", "dread", to=3), {"id": "L6", "type": "rule_changed", "campaignId": "camp", "summary": "The Marsh Hunts"})
        self.put("/api/rules-dm/camp?changed=counts", {"counts": {"own-q7ra": {"table": 5}}}, token=self.dm)
        for who, token, more in self.readers():
            for path, res in self.fetched(token, more):
                with self.subTest(who, path=path):
                    self.assertIsNotNone(res.status)
                    # A cursor is 44 random bytes in hex, and those spelled 777123 once.
                    told = re.sub(rb'"cursor": "[0-9a-f]{88}"', b'"cursor": ""', res.raw)
                    for word in SECRETS:
                        self.assertNotIn(word.encode(), told)
                    self.assertNotIn(b"rules-dm", res.raw)
        whole = b"".join(res.raw for _, res in self.fetched(self.dm))
        self.assertEqual([w for w in SECRETS if w.encode() not in whole], ["Dread"], "the rest is there, and the DM reads it")

    def test_what_is_sent_is_built_from_a_list(self):
        self.assertEqual(self.rules(), {
            "v": 1, "seen": 3,
            "set": {"flanking": {"on": True, "settings": {"gives": "plus2"}}, "minions": {"on": True, "settings": {"count": 4}},
                    "own-k3x9": {"on": True, "settings": {"most": 8}, "only": None, "not": ["bo"]}},
            "own": [{"id": "own-k3x9", "family": "tracks", "name": "Stress", "kind": "tracker", "says": "It mounts.", "onSays": "It counts.",
                     "offSays": "It is kept.", "scope": "hero", "hooks": ["dm:turn"], "source": {"from": "book"},
                     "settings": [{"key": "most", "kind": "number", "says": "How far", "least": 1, "most": 10, "carried": "press"}],
                     "rules": [{"type": "check_bonus", "value": -1}],
                     "steps": [{"from": 5, "says": "Shaken", "rules": [{"type": "check_bonus", "value": -2}]}]}]})
        self.assertEqual(self.rules(self.dm), RULES)

    def test_a_step_is_sent_once_somebody_has_reached_it(self):
        for most, froms in ((4, []), (5, [5]), (9, [5, 9])):
            self.put("/api/rule-counts/camp?changed=counts", {"counts": {"own-k3x9": {"heroes": {"kim": most}}}}, token=self.dm)
            self.assertEqual([s["from"] for s in self.rules()["own"][0].get("steps", [])], froms, most)

    def test_the_counts_of_shown_rules_and_no_other(self):
        want = {"id": "camp", "counts": {"own-k3x9": {"heroes": {"kim": 6, "bo": 2}}}}
        self.assertEqual(self.get("/api/rule-counts", token=self.kim).body, [want])
        self.assertEqual(self.get("/api/rule-counts/camp", token=self.kim).body, want)
        self.assertEqual(self.get("/api/rule-counts/camp", token=self.dm).body, COUNTS)
        # Not shown any more, or no such campaign: there is no such record.
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp"})
        self.sandbox.write_record("rule-counts", "gone", {**COUNTS, "id": "gone"})
        self.assertEqual(self.get("/api/rule-counts", token=self.kim).body, [])
        for rid in ("camp", "gone", "nobody"):
            self.assertEqual(self.get(f"/api/rule-counts/{rid}", token=self.kim).status, 404)

    def test_what_cannot_be_read_sends_nothing(self):
        for broken in (None, [], "PLANTED", 7, {"set": [], "own": []}, {"own": {"PLANTED": 1}}, {"set": "PLANTED"}):
            self.sandbox.write_record("campaigns", "camp", {"id": "camp", "tableRules": broken})
            self.assertEqual(self.rules(), {}, broken)
        odd = [None, 3, "PLANTED", [], {}, {"id": 5}, {"id": "own-aaaa"}, {"id": "own-bbbb", "name": ["PLANTED"], "kind": "words"},
               {**STRESS, "id": "flanking"}, {**STRESS, "id": "own-stress!"}, {**STRESS, "id": "own-cccc", "seen": "secret"},
               {**STRESS, "id": "own-dddd", "hidden": True}]
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "tableRules": {"set": {"flanking": [1], "minions": {"on": "PLANTED", "settings": [
            "PLANTED"], "only": "PLANTED"}, "own-cccc": {"on": True}, "__proto__": {"on": True}}, "own": odd}})
        self.assertEqual(self.rules(), {"set": {"minions": {}}, "own": []})
        for own in ({"settings": {"PLANTED": 1}}, {"settings": [{"key": "PLANTED", "kind": "PLANTED"}, {"key": "PLANTED", "kind": ["PLANTED"]}]}, {"hooks": "PLANTED"},
                    {"rules": [{"type": "hp_max", "value": 777}, {"type": ["PLANTED"]}, "PLANTED"]}, {"source": "PLANTED"},
                    {"steps": [{"from": "PLANTED", "says": "PLANTED"}]}, {"says": 7}, {"kind": "Any Thing PLANTED"}):
            self.sandbox.write_record("campaigns", "camp", {"id": "camp", "tableRules": {"set": {}, "own": [
                {"id": "own-aaaa", "name": "A", "kind": "words", **own}]}})
            self.assertNotIn("PLANTED", json.dumps(self.rules()), own)
            self.assertNotIn("777", json.dumps(self.rules()), own)

    def test_a_text_has_an_end(self):
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "tableRules": {"set": {}, "own": [
            {"id": "own-aaaa", "name": "n" * 5000, "kind": "tracker", "says": "s" * 5000, "onSays": "s" * 5000},
            {"id": "own-aaab", "name": "n" * 5000, "kind": "words", "says": "s" * 5000, "onSays": "s" * 5000}]}})
        # A rule that is nothing but words may be a page of a book.
        self.assertEqual([[len(r[k]) for k in ("name", "says", "onSays")] for r in self.rules()["own"]], [[80, 600, 600], [80, 3000, 600]])

    def test_a_name_nobody_may_read_is_not_told_by_where_a_text_is_cut(self):
        """Cut inside a link, what is left looks like none, and its label stood there."""
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Vex", "shown": False})
        link = "[Baron Vex](people/npc-baron-vex)"
        def rule(text):
            return {"id": "own-aaaa", "name": text(80), "kind": "words", "says": text(3000), "onSays": text(600), "offSays": text(600), "starts": 1,
                    "steps": [{"from": 1, "says": text(400)}], "rules": [{"type": "x", "text": text(400)}],
                    "settings": [{"key": "a", "kind": "choice", "says": text(200), "options": [{"v": "b", "says": text(200)}]}]}
        for back in range(len(link) + 4):
            self.sandbox.write_record("campaigns", "camp", {"id": "camp", "tableRules": {"set": {}, "own": [
                rule(lambda most, back=back: "y" * (most - back) + link + " and more")]}})
            got = json.dumps(self.rules())
            self.assertIn("own-aaaa", got)
            for part in ("Bar", "Vex", "peop", "["  "B"):
                self.assertNotIn(part, got, back)

    def test_what_a_rule_counts_and_whom_it_is_for_names_heroes_and_nobody_else(self):
        """An id is made out of a name."""
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Vex", "shown": False})
        self.put("/api/rule-counts/camp", {"counts": {"own-k3x9": {"heroes": {"npc-baron-vex": 9, "kim": 2}}}}, token=self.dm)
        self.assertEqual(self.get("/api/rule-counts/camp", token=self.kim).body["counts"], {"own-k3x9": {"heroes": {"kim": 2}}})
        self.assertNotIn("steps", self.rules()["own"][0], "and nobody reached a step by it")
        rules = copy.deepcopy(RULES)
        rules["set"]["own-k3x9"].update({"only": ["npc-baron-vex", "kim"], "not": ["npc-baron-vex"]})
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "tableRules": rules})
        self.assertEqual({k: self.rules()["set"]["own-k3x9"][k] for k in ("only", "not")}, {"only": ["kim"], "not": []})

    def test_a_file_that_says_it_is_another_campaign(self):
        """What is secret goes by the name of the file, as everywhere else."""
        self.sandbox.write_record("campaigns", "old", {"id": "WRONG", "name": "Old", "tableRules": {"set": {"dread": {"on": True}, "flanking": {"on": True}}}})
        self.sandbox.write_record("rules-dm", "old", {"id": "old", "hidden": {"set": {"dread": {"on": True}}}})
        self.sandbox.write_record("rule-counts", "old", {"id": "camp", "counts": {"own-k3x9": {"table": 3}, "dread": {"table": 2}}})
        self.assertEqual(self.get("/api/campaigns/old", token=self.kim).body["tableRules"]["set"], {"flanking": {"on": True}})
        for c in self.get("/api/campaigns", token=self.kim).body:
            self.assertNotIn("dread", (c.get("tableRules") or {}).get("set", {}))
        self.assertEqual(self.get("/api/rule-counts/old", token=self.kim).status, 404)
        self.assertEqual([c["id"] for c in self.get("/api/rule-counts", token=self.kim).body], ["camp"])

    def test_a_rule_that_is_secret_too_is_secret(self):
        """Put back from a copy, the campaign may name a rule that was hidden since."""
        back = copy.deepcopy(RULES)
        back["own"].append(HUNT)
        back["set"].update({"own-q7ra": {"on": True}, "dread": {"on": True}})
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "tableRules": back})
        self.write(line(1, "rule_step", "own-q7ra", to=4))
        for path, res in self.fetched(self.kim):
            self.assertNotIn(b"own-q7ra", res.raw, path)
            self.assertNotIn(b"Marsh", res.raw, path)
        # And when nobody can say what is secret, none is sent.
        (self.sandbox.data / "rules-dm" / "camp.json").write_bytes(b"{")
        self.assertEqual(self.rules(), {})
        self.assertEqual(self.get("/api/events", token=self.kim).body, [])

    def test_a_campaign_with_no_rules_is_as_it_was(self):
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp"})
        self.assertNotIn("tableRules", self.get("/api/campaigns/camp", token=self.kim).body)
        self.assertIsNone(self.get("/api/table", token=self.kim).body["rules"])

    def test_a_count_on_a_foe_stays_with_the_dm(self):
        self.sandbox.write_record("encounters", "current", {"id": "current", "showMonsterHp": True, "combatants": [
            {"id": "g", "kind": "monster", "name": "Gob", "ruleCounts": {"own-q7ra": 2}}, {"id": "kim", "kind": "pc", "ruleCounts": {"own-q7ra": 1}}]})
        self.assertNotIn(b"own-q7ra", self.get("/api/encounters/current", token=self.kim).raw)
        self.assertIn(b"own-q7ra", self.get("/api/encounters/current", token=self.dm).raw)


class TheStory(Ruled):
    def ids(self, token=None, query="limit=0"):
        got = self.get(f"/api/events?{query}", token=token or self.kim).body
        return [e["id"] for e in (got["events"] if isinstance(got, dict) else got)]

    def show(self, **rules):
        return self.put("/api/campaigns/camp?changed=tableRules", {"tableRules": rules}, token=self.dm)

    def test_only_the_dm_says_what_a_rule_did(self):
        for kind in ("rule_changed", "rule_step", "rule_roll"):
            self.assertEqual(self.write(line(1, kind, "flanking", on=True), token=self.kim).status, 403, kind)
        self.assertEqual(self.ids(self.dm), [])
        self.assertEqual(self.write(line(1, "rule_changed", "flanking", on=True)).status, 200)
        self.assertEqual(self.ids(), ["L1"])

    def test_a_rule_hidden_later_takes_its_old_lines_with_it(self):
        self.write(line(1, "rule_changed", "own-k3x9", on=True), line(2, "rule_step", "own-k3x9", hero="kim", to=5),
                   line(3, "roll", "own-k3x9", total=12), line(4, "roll", None, total=3), line(5, "rule_changed", "flanking", on=True))
        self.assertEqual(self.ids(), ["L1", "L2", "L3", "L4", "L5"])
        place = self.get("/api/events?cursor=", token=self.kim).body["cursor"]
        self.assertEqual(self.get(f"/api/events?cursor={place}", token=self.kim).body["events"], [])
        self.assertEqual(self.show(v=1, set={"flanking": {"on": True}}, own=[]).status, 200)
        self.assertEqual(self.ids(), ["L4", "L5"])
        self.assertEqual(self.ids(query="limit=2"), ["L4", "L5"])
        got = self.get(f"/api/events?cursor={place}", token=self.kim).body
        self.assertEqual((got["reset"], [e["id"] for e in got["events"]]), (True, ["L4", "L5"]), "a phone that has them lets go of them")
        self.assertEqual(self.ids(self.dm), ["L1", "L2", "L3", "L4", "L5"])

    def test_a_line_nobody_can_judge_is_not_sent(self):
        self.write({"id": "a", "type": "rule_step", "payload": {}, "campaignId": "camp"}, {"id": "b", "type": "rule_step", "campaignId": "camp"},
                   line(3, "rule_step", 7), line(4, "roll", ["flanking"]), {**line(5, "rule_step", "flanking"), "campaignId": "other"},
                   {**line(6, "rule_step", "flanking"), "rule": "own-q7ra"})
        self.assertEqual(self.ids(), [])

    def test_what_a_line_tells(self):
        self.write(line(1, "rule_changed", "minions", on=True, day=14, settings={"count": 4, "worth": 777123}, note="PLANTED", to={"worth": 777123},
                        summary="PLANTED"), {**line(2, "rule_step", "own-k3x9", hero="kim", **{"from": 4, "to": 5}, says="PLANTED"), "summary": "PLANTED"},
                   line(3, "rule_roll", "own-k3x9", dice="1d6", total=3))
        got = self.get("/api/events", token=self.kim)
        self.assertEqual([e["payload"] for e in got.body], [
            {"rule": "minions", "on": True, "day": 14, "settings": {"count": 4}}, {"rule": "own-k3x9", "hero": "kim", "from": 4, "to": 5},
            {"rule": "own-k3x9", "dice": "1d6", "total": 3}])
        self.assertNotIn(b"PLANTED", got.raw)

    def test_a_line_names_a_hero_and_nobody_else(self):
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Baron Vex", "shown": False})
        self.write({**line(1, "rule_step", "own-k3x9", hero="npc-baron-vex", to=4), "characterId": "npc-baron-vex"},
                   {**line(2, "rule_step", "own-k3x9", hero="kim", to=4), "characterId": "kim"})
        for token in (self.kim, None):
            got = self.get("/api/events", token=token)
            self.assertNotIn(b"baron", got.raw)
            self.assertEqual([(e["payload"], e.get("characterId")) for e in got.body],
                             [({"rule": "own-k3x9", "to": 4}, None), ({"rule": "own-k3x9", "hero": "kim", "to": 4}, "kim")])

    def test_no_notice_of_a_secret_rule(self):
        step = {"counts": {"own-q7ra": {"table": 5}}}
        for token in (self.kim, None):
            self.assertEqual(self.heard(lambda: self.put("/api/rules-dm/camp?changed=counts", step, token=self.dm), token), [])
            self.assertEqual(self.heard(lambda: self.write(line(1, "rule_step", "own-q7ra", to=5)), token), [])
            self.assertEqual(self.heard(lambda: self.write(line(2, "rule_step", "own-k3x9", to=5)), token), [("events", None)])
            self.assertEqual(self.heard(lambda: self.write(line(3, "rule_step", "own-q7ra", to=5), line(4, "roll", None)), token), [("events", None)])
            # Only what a player may read of the counts is news to them.
            self.assertEqual(self.heard(lambda: self.put("/api/rule-counts/camp?changed=note", {"note": "x"}, token=self.dm), token), [("pages", None)])
            for n, said in ((1, ("rule-counts", "camp")), (1, ("pages", None)), (2, ("rule-counts", "camp"))):
                counts = {"own-k3x9": {"table": n + (token is None) * 5}, "own-q7ra": {"table": len(self.get("/api/changes?since=0", token=self.dm).raw)}}
                said = said if token else (said[0], None)        # the record goes by the campaign's id, which is made of its name
                self.assertEqual(self.heard(lambda c=counts: self.put("/api/rule-counts/camp?changed=counts", {"counts": c}, token=self.dm), token), [said], n)
            self.assertEqual(self.heard(lambda: self.put("/api/rule-counts/other", {"counts": {}}, token=self.dm), token), [("pages", None)])
        self.assertEqual(self.heard(lambda: self.put("/api/rules-dm/camp?changed=counts", step, token=self.dm), self.dm), [("rules-dm", "camp")])
        self.assertEqual(self.heard(lambda: self.write(line(5, "rule_step", "own-q7ra", to=5)), self.dm), [("events", None)])
        self.assertEqual(self.heard(lambda: self.delete("/api/rules-dm/camp", token=self.dm), self.kim), [])

    def test_a_rule_that_comes_into_sight_is_told_by_every_road(self):
        """Saved, deleted, or a daily copy put back: what a player may read is another campaign then."""
        words = {**HUNT, "id": "own-lamp1"}
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "tableRules": {**RULES, "own": [words], "set": {"own-lamp1": {"on": True}}}})
        self.sandbox.write_record("rules-dm", "camp", {"id": "camp"})
        hides = {"id": "camp", "hidden": {"set": {"own-lamp1": {"on": True}}, "own": [words]}}
        may = lambda: [r["id"] for r in self.get("/api/campaigns/camp", token=self.kim).body["tableRules"]["own"]]
        def back():
            if not days:
                days.append(next(c for c in self.get("/api/copies", token=self.dm).body["copies"] if c["kind"] == "rules-dm")["days"][0]["day"])
            return self.post("/api/copies/restore", {"kind": "rules-dm", "id": "camp", "day": days[0]}, token=self.dm)
        days = []
        self.assertEqual(may(), ["own-lamp1"])
        for road, left in ((lambda: self.put("/api/rules-dm/camp", hides, token=self.dm), []),
                           (lambda: self.delete("/api/rules-dm/camp", token=self.dm), ["own-lamp1"]), (back, [])):
            self.assertEqual(self.heard(road, self.kim), [("campaigns", "camp")])
            self.assertEqual(may(), left)
        self.assertEqual(self.heard(back, self.kim), [], "the same again is no news")


class WhatIsSaved(Ruled):
    def save(self, rules, **kw):
        return self.put("/api/campaigns/camp?changed=tableRules", {"tableRules": rules}, token=kw.get("token", self.dm))

    def test_a_player_writes_none_of_it(self):
        for kind in ("rules-dm", "rule-counts", "campaigns"):
            for rid in ("camp", "nobody"):
                self.assertEqual(self.put(f"/api/{kind}/{rid}", {"id": rid}, token=self.kim).status, 403, kind)
                self.assertEqual(self.delete(f"/api/{kind}/{rid}", token=self.kim).status, 403, kind)
        there, none = (self.put(f"/api/rules-dm/{r}", {}, token=self.kim).raw for r in ("camp", "nobody"))
        self.assertEqual(there, none)
        self.assertEqual(self.save(RULES).status, 200)

    def test_no_rule_reaches_a_score_a_dc_or_the_most_hit_points(self):
        for kind, more in FIXED.items():
            bad = {"type": kind, **more}
            for own in ({"rules": [bad]}, {"steps": [{"from": 1, "says": "x", "rules": [bad]}]},
                        {"spend": [{"type": "action_option", "lay": [{"rules": [bad]}]}]}):
                res = self.save({"set": {}, "own": [{"id": "own-aaaa", "name": "A", "kind": "effect", **own}]})
                self.assertEqual(res.status, 400, (kind, own))
                self.assertIn("ability score", res.body["error"])
        self.assertEqual(self.rules(self.dm), RULES, "and nothing was written")
        # Every word of a substitution but the ones that are named.
        self.assertEqual(self.save({"set": {}, "own": [{"id": "own-aaaa", "name": "A", "kind": "effect", "rules": [
            {**FIXED["ability_substitution"], "type": "ability_substitution", "scope": ["initiative", "attack", "spell_attack", "save", "unarmored_defense"]}, {"type": "check_bonus", "value": 1}]}]}).status, 200)
        self.assertEqual(self.save({"set": {}, "own": [{"id": "own-aaaa", "name": "A", "kind": "effect", "rules": [
            {"type": "ability_substitution", "replace": "con", "with": "str"}]}]}).status, 400, "without a scope it is every use of the score")
        for scope in ("undefined", "all", "save_dc", "hp", "", None, ["attack"]):       # hit points are read with no scope, which JavaScript calls "undefined"
            self.assertEqual(self.save({"set": {}, "own": [{"id": "own-aaaa", "name": "A", "kind": "effect", "rules": [
                {"type": "ability_substitution", "replace": "con", "with": "cha", "scope": ["attack", scope]}]}]}).status, 400, scope)

    def test_a_new_record_is_judged_whole(self):
        """With `?changed=` and no record there yet, all of what was sent is written."""
        bad = {"id": "own-aaaa", "name": "A", "kind": "effect", "rules": [{"type": "hp_max", "value": 50}]}
        for kind, body in (("campaigns", {"name": "F", "tableRules": {"set": {}, "own": [bad]}}),
                           ("campaigns", {"name": "F", "tableRules": {"set": {}, "own": [{**HUNT, "secret": True}]}}),
                           ("rules-dm", {"log": [], "hidden": {"set": {"flanking": {"on": True}}}})):
            res = self.put(f"/api/{kind}/fresh?changed={next(iter(body))}", body, token=self.dm)
            self.assertEqual(res.status, 400, body)
            self.assertFalse((self.sandbox.data / kind / "fresh.json").exists())
        self.assertEqual(self.put("/api/campaigns/fresh?changed=name", {"name": "F", "tableRules": {"set": {}}}, token=self.dm).status, 200)

    def test_what_the_dm_keeps_beside_the_secret_rules_is_looked_at_too(self):
        for key, value in (("sets", [{"name": "a", "own": [{"id": "own-aaaa", "rules": [{"type": "hp_max", "value": 1}]}]}]),
                           ("wait", {"minions": {"to": {"rules": [{"type": "spell_dc", "value": 1}]}}})):
            self.assertEqual(self.put(f"/api/rules-dm/camp?changed={key}", {key: value}, token=self.dm).status, 400, key)
        self.assertEqual(self.put("/api/rules-dm/camp", DMS, token=self.dm).status, 200)

    def test_an_id_is_the_apps_or_its_own(self):
        for rid in ("flanking", "stress", "own-", "own-K3X9", "own-a b", "__proto__", 7, None):
            self.assertEqual(self.save({"set": {}, "own": [{"id": rid, "name": "A", "kind": "words"}]}).status, 400, rid)
        twice = {"id": "own-aaaa", "name": "A", "kind": "words"}
        self.assertEqual(self.save({"set": {}, "own": [twice, twice]}).status, 400)
        for name in ("__proto__", "constructor", "prototype"):
            self.assertEqual(self.save({"set": {name: {"on": True}}, "own": []}).status, 400, name)
            self.assertEqual(self.save({"set": {}, "own": [{**twice, "settings": [{name: 1}]}]}).status, 400, name)
        for broken in ([], "x", 7, {"set": []}, {"own": {}}, {"set": {"flanking": 1}}, {"own": [3]}):
            self.assertEqual(self.save(broken).status, 400, broken)
        self.assertEqual(self.save({**twice, **{"set": {}, "own": [{**twice, "seen": "secret"}]}}).status, 400, "a secret rule is not in the campaign")
        for sound in (None, {}, {"set": {}}, {"set": {"flanking": {"on": False}}, "own": [twice]}):
            self.assertEqual(self.save(sound).status, 200, sound)

    def test_a_save_of_something_else_goes_through(self):
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "tableRules": []})
        self.assertEqual(self.put("/api/campaigns/camp?changed=day", {"day": 3}, token=self.dm).status, 200)
        self.assertEqual(self.put("/api/campaigns/camp", {"id": "camp", "tableRules": []}, token=self.dm).status, 400)

    def test_a_rule_that_moves_a_number_is_no_secret(self):
        def hide(record):
            return self.put("/api/rules-dm/camp?changed=hidden", {"hidden": {"set": {}, "own": [record]}}, token=self.dm)
        self.assertEqual(hide(HUNT).status, 200)
        for more in ({"rules": [{"type": "check_bonus", "value": -1}]}, {"steps": [{"from": 1, "rules": [{"type": "check_bonus", "value": -1}]}]},
                     {"spend": [{"type": "action_option"}]}, {"whose": "player"}, {"hooks": ["roll:attack:melee"]}, {"hooks": ["dm:day", "rest"]},
                     {"kind": "variant", "hooks": []}, {"kind": "gate", "hooks": []}, {"id": "flanking"}):
            self.assertEqual(hide({**HUNT, **more}).status, 400, more)
        for rid, status in (("flanking", 400), ("dread", 200), ("not-in-the-book-any-more", 200)):
            res = self.put("/api/rules-dm/camp?changed=hidden", {"hidden": {"set": {rid: {"on": True}}, "own": []}}, token=self.dm)
            self.assertEqual(res.status, status, rid)

    def test_naming_a_rule_does_not_make_it_secret(self):
        def hide(ids, own=()):
            return self.put("/api/rules-dm/camp?changed=hidden", {"hidden": {"set": {i: {"on": True} for i in ids}, "own": list(own)}}, token=self.dm).status
        self.assertEqual(hide(["own-k3x9"]), 400, "it is in the campaign, and it moves a number")
        self.assertEqual(hide(["own-k3x9"], [{**HUNT, "id": "own-k3x9"}]), 400, "and so it does beside another of its id")
        self.assertEqual(hide(["own-zzzz"]), 400, "nobody knows what it is")
        self.assertEqual(self.rules()["own"][0]["id"], "own-k3x9")
        self.assertEqual(hide(["own-q7ra"], [HUNT]), 200)
        for broken in (b"{", b"[]", None):
            table.RULE_BOOK.unlink() if broken is None else table.RULE_BOOK.write_bytes(broken)
            self.assertEqual(hide(["flanking"]), 400, "a book nobody can read says nothing of a rule")


class TheStamp(Ruled):
    def stamp(self, token=None):
        return self.get("/api/table", token=token or self.kim).body["rules"]

    def test_it_changes_with_what_is_shown_and_with_nothing_else(self):
        first = self.stamp()
        self.assertRegex(first, r"\A[0-9a-f]{12}\Z")
        self.assertEqual(self.stamp(self.dm), first)
        rules = copy.deepcopy(RULES)
        rules["set"]["minions"]["settings"]["worth"] = 5
        self.put("/api/campaigns/camp?changed=tableRules", {"tableRules": rules}, token=self.dm)
        self.put("/api/rules-dm/camp?changed=counts", {"counts": {}}, token=self.dm)
        self.put("/api/rule-counts/camp?changed=counts", {"counts": {"own-k3x9": {"heroes": {"kim": 10}}}}, token=self.dm)
        self.assertEqual(self.stamp(), first)
        rules["set"]["flanking"]["settings"]["gives"] = "adv"
        self.put("/api/campaigns/camp?changed=tableRules", {"tableRules": rules}, token=self.dm)
        self.assertNotEqual(self.stamp(), first)


    def lay(self, change):
        rules = copy.deepcopy(RULES)
        change(rules)
        self.assertEqual(self.put("/api/campaigns/camp?changed=tableRules", {"tableRules": rules}, token=self.dm).status, 200)

    def test_nobody_can_guess_at_a_hidden_person_by_it(self):
        """A player has all that it is made of, so a guess at a hidden id could be tried until the stamp fits."""
        stamps, seen = set(), []
        for who in ("npc-baron-vex", "npc-old-tom"):
            self.sandbox.write_record("npcs", who, {"id": who, "name": who, "shown": False})
            self.lay(lambda r, w=who: (r["own"][0].update(says=f"Beware of [](people/{w}) here."), r["set"]["own-k3x9"].update({"not": ["bo", w]})))
            stamps.add(self.stamp())
            seen.append(self.rules())
        self.assertEqual(seen[0], seen[1])
        self.assertEqual((seen[0]["own"][0]["says"], seen[0]["set"]["own-k3x9"]["not"]), ("Beware of ... here.", ["bo"]))
        self.assertEqual(len(stamps), 1)

    def test_rules_that_go_too_deep_stop_nobody(self):
        deep = '{"a":' * 3000 + '"[x](people/npc-x)"' + "}" * 3000
        whole = json.dumps({"id": "camp", "name": "Camp", "tableRules": {"v": 1, "set": {}, "own": [{"id": "own-k3x9", "x": "DEEP"}]}})
        (self.sandbox.data / "campaigns" / "camp.json").write_text(whole.replace('"DEEP"', deep), encoding="utf-8")
        got = self.get("/api/table", token=self.kim)
        self.assertEqual((got.status, got.body["rules"]), (200, None))

    def test_it_changes_when_somebody_in_it_is_shown_or_is_gone(self):
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Baron Vex", "shown": False})
        self.lay(lambda r: (r["own"][0].update(says="Beware of [](people/npc-baron-vex) here."), r["set"]["own-k3x9"].update({"not": ["bo"]})))
        hidden = self.stamp()
        self.assertEqual(self.put("/api/npcs/npc-baron-vex?changed=shown", {"shown": True}, token=self.dm).status, 200)
        shown = self.stamp()
        self.assertIn("Baron Vex", self.rules()["own"][0]["says"])
        self.assertNotEqual(shown, hidden)
        (self.sandbox.data / "characters" / "bo.json").unlink()
        self.assertEqual(self.rules()["set"]["own-k3x9"]["not"], [])
        self.assertNotEqual(self.stamp(), shown)


class ThePlacesThatAsk(unittest.TestCase):
    def test_both_kinds_are_in_every_list(self):
        for kind in ("rules-dm", "rule-counts"):
            for rules in (serve.KINDS, table.SHARED_KINDS, table.HIDES_WHOLE, table.PLAYER_SEES, serve.COPY_KINDS):
                self.assertIn(kind, rules)
        self.assertIn("rules-dm", table.DMS_OWN)
        for profile in ({"role": "player"}, KIM, {}, {"role": "DM"}):
            self.assertIsNone(table.redact_rules_dm({**DMS, "shown": True, "public": True}, profile))
        self.assertEqual([table.redact_rules_dm(DMS, p) for p in (None, {"role": "dm"})], [DMS, DMS])

    def test_every_field_of_an_effect_the_app_knows_is_let_through(self):
        """A field that a phone is not sent moves its numbers by nothing, and nobody would know."""
        text = (ROOT / "app" / "homebrew" / "effects.js").read_text(encoding="utf-8")
        fields = {f for block in re.findall(r"(?:fields|measured): \{(.*?)\}", text, re.S) for f in re.findall(r"(\w+): '", block)}
        self.assertGreater(len(fields), 30)
        # "gives" is sent since a hero can give themselves Hit Points as well, which the sheet reads.
        # Help for friends is played in the test fights of the DM's own screen. No table rule is of that kind, and no sheet reads it.
        help_only = {"to", "feet", "lasts", "react", "self", "conc"}
        block = re.search(r"\n  friend_help: \{.*?\n  \},", text, re.S)[0]
        others = {f for part in re.findall(r"(?:fields|measured): \{(.*?)\}", text.replace(block, ""), re.S) for f in re.findall(r"(\w+): '", part)}
        self.assertEqual(others & help_only, set(), "the day another kind has one of these, a phone has to be sent it")
        self.assertEqual(fields - table.EFFECT_FIELDS - help_only, {"byLevel", "entries"}, "two tables, which no table rule has")
        for path in ("app/core/derive.js", "app/core/tablerules.js", "app/core/ruledesk.js", "app/modes/dm/mechanics.js"):
            self.assertNotIn("friend_help", (ROOT / path).read_text(encoding="utf-8"), path)


if __name__ == "__main__":
    unittest.main()
