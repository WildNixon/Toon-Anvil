"""No player learns of a foe before the DM rolls initiative.

The first half asks the server by hand, as a curious player would: the fight
itself, the change feed, the Story, a list for a backup and the doors that take
the name of a row. The second half drives a desk and two phones.
"""
from __future__ import annotations

import json
import re
import unittest

import tests.test_cards as cards
from tests._harness import Sandbox, table
from tests.test_cards import AtTheTable
from tests.test_private import Seated

setUpModule, tearDownModule = cards.setUpModule, cards.tearDownModule

AT = "/api/encounters/current"
DM = {"id": "p-dm", "role": "dm", "characterIds": []}
ANN = {"id": "p-ann", "role": "player", "characterIds": ["ann"]}


def hero(rid, who, name, **more):
    return {"id": rid, "kind": "pc", "characterId": who, "side": "ally", "name": name, "level": 3, "ac": 15, "hp": 20, "hpMax": 20,
            "temp": 0, "init": None, "initMod": 2, "conditions": [], "notes": "", **more}


def foe(rid, name, **more):
    return {"id": rid, "kind": "monster", "monsterId": "zorg", "side": "enemy", "name": name, "ac": 13, "hp": 9, "hpMax": 9, "temp": 0,
            "init": None, "initMod": 1, "conditions": ["Prone"], "notes": "SECRETNOTE", "xp": 50, "tell": "SECRETTELL",
            "x": .4, "y": .5, "picture": "SECRETPIC", **more}


def lined(*rows, **more):
    return {"id": "current", "name": "SECRETNAME", "round": 0, "turn": 0, "started": False, "showMonsterHp": True, "fightId": None,
            "edit": 7, "by": "desk", "gone": [], "timers": [], "call": None, "notes": None, "updatedAt": "2026-12-27T10:00:00Z",
            "combatants": list(rows), **more}


FULL = lined(
    foe("c1", "Zorg 1"), foe("c2", "Zorg 2", hp=2), hero("c3", "ann", "Ann", x=.1, y=.2, initBy="player", init=14),
    foe("c4", "Zorg 3", side="ally"), {**foe("c5", "Zorg Prime"), "kind": "custom", "side": "ally"}, hero("c6", "bo", "Bo"),
    timers=[{"id": "t9", "on": "c3", "name": "Zorg grip", "at": "end", "whose": "c1", "turns": 2}, {"id": "t8", "on": "c1", "name": "Dodging", "at": "never"}],
    call={"id": "s-1", "ability": "dex", "dc": 13, "label": "Zorg breath", "showDc": False, "targets": ["c1", "c3", "c6"],
          "answers": {"c1": {"total": 9}, "c6": {"total": 12, "nat": 10, "by": "player", "pass": False}}},
    effects={"c1": [{"id": "e1", "name": "Zorgmark", "from": {"hero": "ann", "name": "Ann"}, "time": {}, "rules": []}]},
    casts={"e": 1}, asked=["e"], heard=["h"], struck=["s"], blows={"s": "f1"}, early=["y"], mystery="zorg")
TELLS = re.compile(r"zorg|secret|monster|enemy|\bc\d\b|desk|updatedAt|edit|showMonsterHp", re.I)


class TheRecord(unittest.TestCase):
    """redact_encounter, as a function."""

    def setUp(self):
        self.sb = Sandbox().__enter__()
        self.addCleanup(self.sb.__exit__, None, None, None)

    def test_only_the_heroes_are_in_it(self):
        out = table.redact_encounter(FULL, ANN)
        self.assertEqual([c["name"] for c in out["combatants"]], ["Ann", "Bo"])
        self.assertEqual((out["started"], out["round"], out["turn"]), (False, 0, 0))
        self.assertIsNone(TELLS.search(json.dumps(out)), out)
        ann = out["combatants"][0]
        self.assertEqual((ann["characterId"], ann["init"], ann["initBy"], ann["hp"], ann["x"]), ("ann", 14, "player", 20, .1))

    def test_a_save_that_is_asked_reaches_the_heroes_and_names_nobody(self):
        call = table.redact_encounter(FULL, ANN)["call"]
        rows = {c["name"]: c["id"] for c in table.redact_encounter(FULL, ANN)["combatants"]}
        self.assertEqual((call["id"], call["ability"], call["targets"]), ("s-1", "dex", [rows["Ann"], rows["Bo"]]))
        self.assertEqual(call["answers"], {rows["Bo"]: {"total": 12, "nat": 10, "by": "player"}})
        self.assertNotIn("dc", call)
        only = {**FULL, "call": {**FULL["call"], "targets": ["c1"], "answers": {}}}
        self.assertNotIn("call", table.redact_encounter(only, ANN))

    def test_without_a_hero_there_is_no_fight_at_all(self):
        for rows in ((), (foe("c1", "Zorg"),), (foe("c1", "Zorg", side="ally"),), (hero("c1", "zorg", "Zorg", side="enemy"),), ("odd",)):
            self.assertIsNone(table.redact_encounter(lined(*rows), ANN), rows)
        self.assertIsNone(table.redact_encounter({"id": "current"}, ANN))

    def test_the_dm_and_a_game_without_a_table_have_all_of_it(self):
        for who in (DM, None):
            self.assertEqual(table.redact_encounter(FULL, who), FULL)

    def test_once_it_began_everybody_is_there_and_what_was_hidden_stays_so(self):
        self.sb.write_record("maps", "m-secret", {"id": "m-secret", "shown": False})
        rows = [foe("c1", "Zorg 1", mapId="m-secret"), hero("c3", "ann", "Ann")]
        out = table.redact_encounter(lined(*rows, started=True, round=1, fightId="f-1", showMonsterHp=False), ANN)
        self.assertEqual([c["id"] for c in out["combatants"]], ["c1", "c3"])
        zorg = out["combatants"][0]
        self.assertEqual((zorg["band"], zorg["hpHidden"]), ("unhurt", True))
        for key in ("hp", "hpMax", "xp", "x", "y", "mapId"):
            self.assertNotIn(key, zorg)


class AtTheDoors(Seated):
    """Every way to the server that a phone has."""

    def line_up(self, *rows, **more):
        res = self.put(AT, lined(*rows, **more), token=self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def news(self, token, since):
        got = self.get(f"/api/changes?since={since}", token=token).body
        return got["rev"], [(c["kind"], c["id"]) for c in got["changes"]]

    def test_the_fight_the_list_and_the_look_as_a_player(self):
        self.line_up(foe("c1", "Zorg"))
        self.assertEqual(self.get(AT, token=self.ann).status, 404)
        self.assertEqual(self.get("/api/encounters", token=self.ann).body, [])
        self.assertEqual(self.get(AT, token=self.dm).body["combatants"][0]["name"], "Zorg")
        self.sandbox.write_record("encounters", "current", FULL)
        for path, token in ((AT, self.ann), (f"{AT}?as=p-ann", self.dm), (f"{AT}?whole=1", self.ann), ("/api/encounters?whole=1", self.ann), (AT, None)):
            raw = self.get(path, token=token).raw.decode()
            self.assertIn("Bo", raw, path)
            self.assertIsNone(TELLS.search(raw), (path, raw))
        self.assertEqual(len(self.get(AT, token=self.dm).body["combatants"]), 6, "the DM's second device")

    def test_the_change_feed_does_not_count_the_foes(self):
        self.line_up(hero("c1", "ann", "Ann"))
        rev, _ = self.news(self.ann, 0)
        for n in range(1, 4):
            self.line_up(hero("c1", "ann", "Ann", hp=20 - n), *(foe(f"c{i + 1}", f"Zorg {i}") for i in range(1, n + 1)))
        now, seen = self.news(self.ann, rev)
        self.assertEqual({k for k, _ in seen}, {"pages"}, "as every save of a hidden page is")
        self.assertEqual({i for _, i in seen}, {None})
        _, mine = self.news(self.dm, rev)
        self.assertEqual(mine, [("encounters", "current")] * 3, "the DM's second device hears of each")
        # A hero added is news, and so is the start.
        self.line_up(hero("c1", "ann", "Ann"), hero("c9", "bo", "Bo"), foe("c2", "Zorg 1"))
        now, seen = self.news(self.ann, now)
        self.assertEqual(seen, [("encounters", "current")])
        self.line_up(hero("c1", "ann", "Ann"), hero("c9", "bo", "Bo"), foe("c2", "Zorg 1"), started=True, round=1, fightId="f-1")
        now, seen = self.news(self.ann, now)
        self.assertEqual(seen, [("encounters", "current")])
        self.assertEqual([c["name"] for c in self.get(AT, token=self.ann).body["combatants"]], ["Ann", "Bo", "Zorg 1"])

    def test_the_next_fight_is_hidden_again_and_so_is_putting_it_away(self):
        self.line_up(foe("c1", "Zorg"), started=True, round=1, fightId="f-1")
        rev, _ = self.news(self.ann, 0)
        self.assertEqual(self.delete(AT, token=self.dm).status, 200)
        rev, seen = self.news(self.ann, rev)
        self.assertEqual(seen, [("encounters", "current")], "that it is over is said")
        self.line_up(foe("c2", "Zorg Prime"))
        self.assertEqual(self.get(AT, token=self.ann).status, 404)
        self.assertEqual(self.delete(AT, token=self.dm).status, 200)
        _, seen = self.news(self.ann, rev)
        self.assertEqual(seen, [("pages", None)] * 2)

    def test_the_story_names_nobody_before_the_start(self):
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"), {**foe("c3", "Quill"), "kind": "custom", "side": "ally"})
        rev, _ = self.news(self.ann, 0)

        def say(kind, payload, who=None, token=self.dm, **more):
            res = self.post("/api/events", {"id": f"e-{kind}-{len(str(payload))}", "type": kind, "characterId": who, "payload": payload, **more}, token=token)
            self.assertEqual(res.status, 200, res.raw)
        say("damage_dealt", {"target": "Zorg 1", "amount": 4, "via": "stage"})
        say("damage_taken", {"target": "Quill", "amount": 4, "via": "stage"})
        say("kill", {"name": "Zorg 1", "target": "Zorg 1"}, "ann")
        say("concentration_broken", {"spell": "Hold Person"})
        say("effect_given", {"name": "Bane", "to": ["Ann", "Zorg 1"]}, "ann")
        _, seen = self.news(self.ann, rev)
        self.assertEqual(seen, [("pages", None)] * 5)
        self.assertEqual(self.get("/api/events", token=self.ann).body, [])
        self.assertEqual(self.get("/api/events?as=p-everybody", token=self.dm).body, [], "what a recap is drafted from")
        self.assertEqual(len(self.get("/api/events", token=self.dm).body), 5)
        # What the heroes do goes on being said, and so does what the DM tells of a person of that name.
        say("damage_taken", {"target": "Ann", "amount": 3, "via": "dm"}, "ann")
        say("initiative", {"total": 14}, "ann", self.ann)
        say("npc_met", {"name": "Quill"}, "ann")
        self.assertEqual([e["type"] for e in self.get("/api/events", token=self.ann).body], ["damage_taken", "initiative", "npc_met"])
        # The desk's fight starts a moment before the record says so.
        say("damage_dealt", {"target": "Zorg 1", "amount": 4}, None, fightId="f-1")
        self.assertEqual(self.get("/api/events", token=self.ann).body[-1]["type"], "damage_dealt")

    def test_a_player_can_neither_mark_a_line_nor_ask_with_one(self):
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"))
        for name in ("Zorg 1", "Nobody"):
            self.post("/api/events", {"id": f"e-{name}", "type": "damage_dealt", "characterId": "ann", "unmet": True,
                                      "payload": {"target": name, "amount": 1}}, token=self.ann)
        self.assertEqual([e["payload"]["target"] for e in self.get("/api/events", token=self.ann).body], ["Zorg 1", "Nobody"])

    def test_a_row_that_is_not_known_yet_is_one_that_is_not_there(self):
        for who, name in (("ann", "Ann"), ("bo", "Bo")):
            self.sandbox.write_record("characters", who, {"id": who, "name": name, "hp": {"current": 5, "max": 20}, "inventory": [], "effects": [],
                                                          "classes": [{"class": "cleric", "level": 3}]})
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"), {**foe("c3", "Quill"), "kind": "custom", "side": "ally"})

        def ask(row, n, **more):
            return self.post("/api/give", {"act": f"act-{row}-{n}", "by": "ann", "to": [{"row": row}], **more}, token=self.ann)
        for n, more in enumerate(({"do": "give", "key": "bless"}, {"do": "heal", "amount": 3})):
            none = ask("c77", n, **more)
            for row in ("c2", "c3"):
                got = ask(row, n, **more)
                self.assertEqual((got.status, got.raw), (none.status, none.raw), (row, more))
                self.assertEqual(got.status, 404)
        lift = [self.post("/api/give", {"act": f"act-lift-{r}", "do": "end", "on": {"row": r}, "effect": "e"}, token=self.ann) for r in ("c2", "c77")]
        self.assertEqual((lift[0].status, lift[0].raw), (lift[1].status, lift[1].raw))

    def test_what_a_foe_lays_on_a_hero_before_the_start_does_not_say_who(self):
        self.sandbox.write_record("characters", "ann", {"id": "ann", "name": "Ann", "hp": {"current": 5, "max": 20}, "effects": []})
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"))
        res = self.post("/api/give", {"act": "act-dm-1", "do": "give", "by": "c2", "to": [{"hero": "ann"}],
                                      "own": {"name": "Hex", "says": "", "rules": []}, "time": {}}, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)
        raw = self.get("/api/characters/ann", token=self.ann).raw + self.get("/api/events", token=self.ann).raw
        self.assertIn(b"Hex", raw)
        self.assertNotIn(b"Zorg", raw)
        self.assertNotIn(b'"c2"', raw)

    def hexed(self, time, row="c2", **more):
        return self.post("/api/give", {"act": f"act-dm-{len(str(time))}-hex", "do": "give", "by": row, "to": [{"hero": "ann"}],
                                       "own": {"name": "Hex", "says": "", "rules": []}, "time": time, **more}, token=self.dm)

    def on_ann(self, token=None):
        return self.get("/api/characters/ann", token=token or self.ann).body["effects"]

    def test_what_it_laid_ends_by_its_own_turn_once_the_fight_runs(self):
        self.sandbox.write_record("characters", "ann", {"id": "ann", "name": "Ann", "hp": {"current": 5, "max": 20}, "effects": []})
        rows = hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"), foe("c3", "Zorg 2")
        self.line_up(*rows)
        self.assertEqual(self.hexed({"turn": "end", "of": "giver"}).status, 200)
        self.assertEqual(self.on_ann()[0]["from"], {"name": "the DM", "dm": True})
        rev, _ = self.news(self.ann, 0)
        self.line_up(*rows, edit=8)               # a save of the page, which does not know who
        for path in (AT, "/api/encounters", "/api/characters/ann", "/api/events"):
            self.assertIsNone(TELLS.search(self.get(path, token=self.ann).raw.decode().replace("updatedAt", "")), path)
        self.line_up(*rows, started=True, round=1, fightId="f-1")
        for token in (self.ann, self.dm):
            one, = self.on_ann(token)
            self.assertEqual(one["from"], {"name": "Zorg 1", "row": "c2"})
            self.assertEqual((one["ends"]["of"], one["ends"]["round"], one["ends"]["when"]), ("c2", 1, "end"))
        self.assertNotIn("givers", self.get(AT, token=self.dm).body)
        self.line_up(*rows, started=True, round=1, turn=1, fightId="f-1")
        self.assertNotIn("over", self.on_ann()[0])
        self.line_up(*rows, started=True, round=1, turn=2, fightId="f-1")
        self.assertEqual([e.get("over") for e in self.on_ann()], [{"why": "time"}])

    def test_two_foes_lay_the_same_and_one_lays_it_twice(self):
        for who in ("ann", "bo"):
            self.sandbox.write_record("characters", who, {"id": who, "name": who.title(), "hp": {"current": 5, "max": 20}, "effects": []})
        rows = hero("c1", "ann", "Ann"), hero("c4", "bo", "Bo"), foe("c2", "Zorg 1"), foe("c3", "Zorg 2")
        self.line_up(*rows)
        self.assertEqual(self.hexed({}, act="act-on-bo", to=[{"hero": "bo"}]).status, 200)
        bo = self.get("/api/characters/bo", token=self.dm).body
        for n, row in enumerate(("c2", "c3", "c2")):
            self.assertEqual(self.hexed({"turn": "end", "of": "giver"}, row, act=f"act-hex-{n}").status, 200)
        self.assertEqual([e["from"]["name"] for e in self.on_ann()], ["the DM"] * 2)
        self.assertEqual(self.get("/api/characters/bo", token=self.dm).body, bo, "nobody else's sheet is written")
        self.line_up(*rows, started=True, round=1, fightId="f-1")
        self.assertEqual(sorted(e["from"]["row"] for e in self.on_ann()), ["c2", "c3"])

    def test_what_a_foe_holds_by_a_spell_ends_when_they_let_go_of_it(self):
        self.sandbox.write_record("characters", "ann", {"id": "ann", "name": "Ann", "hp": {"current": 5, "max": 20}, "effects": []})
        ann, held = hero("c1", "ann", "Ann"), {"concentrating": "Bane", "concentrationId": "k-1"}
        self.line_up(ann, foe("c2", "Zorg 1", **held))
        res = self.post("/api/give", {"act": "act-bane", "do": "give", "by": "c2", "to": [{"hero": "ann"}], "key": "bane"}, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)
        self.assertNotIn("hold", self.on_ann()[0])
        self.line_up(ann, foe("c2", "Zorg 1", **held), started=True, round=1, fightId="f-1")
        self.assertEqual(self.on_ann()[0]["hold"]["by"], "c2")
        self.line_up(ann, foe("c2", "Zorg 1"), started=True, round=1, fightId="f-1")
        self.assertEqual(self.on_ann(), [])

    def test_who_was_taken_out_before_the_start_is_not_named_by_it(self):
        self.sandbox.write_record("characters", "ann", {"id": "ann", "name": "Ann", "hp": {"current": 5, "max": 20}, "effects": []})
        rows = hero("c1", "ann", "Ann"), foe("c3", "Quill")
        self.line_up(*rows, foe("c2", "Zorg 1"))
        self.assertEqual(self.hexed({"turn": "end", "of": "giver"}).status, 200)
        self.line_up(*rows, started=True, round=1, fightId="f-1")
        self.assertEqual([e["from"] for e in self.on_ann()], [{"name": "the DM", "dm": True}])

    def test_who_gave_it_is_the_servers_to_keep_and_nobody_elses_to_read(self):
        given = {"x": {"from": {"name": "Zorg 1", "row": "c2"}}}
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"), givers=given)
        self.assertNotIn("givers", self.get(AT, token=self.dm).body, "no page writes it")
        for started in (False, True):
            self.assertNotIn("givers", table.redact_encounter(lined(hero("c1", "ann", "Ann"), started=started, givers=given), ANN))

    def closed(self):
        """What the one screen without a table does before it opens one."""
        self.assertEqual(self.post("/api/table/close", {}, token=self.dm).status, 200)

    def test_a_line_from_before_the_table_opened_names_nobody(self):
        self.closed()
        page = [{"name": "Zorg 1", "kind": "monster", "characterId": None}, {"name": "Bo", "kind": "pc", "characterId": "bo"}]
        for n, (kind, who, said, unmet) in enumerate((
                ("damage_dealt", None, {"target": "Zorg 1", "amount": 4}, page), ("kill", "ann", {"name": "Zorg 1"}, page),
                ("damage_taken", "ann", {"target": "Ann", "amount": 4}, page), ("damage_taken", "bo", {"target": "Bo", "amount": 4}, page),
                ("npc_met", "ann", {"name": "Zorg 1"}, page), ("damage_dealt", None, {"target": "Ogre", "amount": 4}, []))):
            res = self.post("/api/events", {"id": f"e-{n}", "type": kind, "characterId": who, "payload": said, "unmet": unmet})
            self.assertEqual(res.status, 200, res.raw)
        self.assertEqual([e["id"] for e in self.get("/api/events").body if e.get("unmet")], ["e-0", "e-1"])
        self.assertEqual({e.get("unmet") for e in self.get("/api/events").body}, {None, True}, "the names are not kept")
        self.open()
        self.assertEqual([e["id"] for e in self.get("/api/events", token=self.ann).body], ["e-2", "e-3", "e-4", "e-5"])
        self.assertEqual(len(self.get("/api/events", token=self.dm).body), 6)

    def test_a_line_up_the_server_holds_counts_with_no_table_too(self):
        self.closed()
        self.sandbox.write_record("encounters", "current", lined(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1")))
        self.post("/api/events", {"id": "e-1", "type": "damage_dealt", "characterId": None, "payload": {"target": "Zorg 1", "amount": 4}})
        self.open()
        self.assertEqual(self.get("/api/events", token=self.ann).body, [])

    def test_what_a_foe_laid_before_the_table_opened_does_not_say_who(self):
        self.sandbox.write_record("characters", "ann", {"id": "ann", "name": "Ann", "hp": {"current": 5, "max": 20}, "effects": []})
        self.closed()
        rows = hero("c1", "ann", "Ann"), foe("c2", "Zorg 1")
        self.assertEqual(self.hexed({"turn": "end", "of": "giver"}, fight=lined(*rows)).status, 200)
        self.assertEqual(self.on_ann(self.dm)[0]["from"], {"name": "Zorg 1", "row": "c2"}, "whoever plays alone is told")
        self.open()
        self.line_up(*rows)
        for path in ("/api/characters/ann", "/api/characters", "/api/events"):
            self.assertNotIn(b"Zorg", self.get(path, token=self.ann).raw, path)
        self.line_up(*rows, started=True, round=1, fightId="f-1")
        self.assertEqual(self.on_ann()[0]["from"], {"name": "Zorg 1", "row": "c2"})

    def test_the_foe_on_the_page_counts_before_its_save_has_arrived(self):
        page = [{"name": "Zorg 9", "kind": "monster"}]
        for n, token in enumerate((self.dm, self.ann)):
            self.post("/api/events", {"id": f"e-{n}", "type": "damage_dealt", "characterId": "ann", "unmet": page,
                                      "payload": {"target": "Zorg 9", "amount": 1}}, token=token)
        self.assertEqual([(e["id"], e.get("unmet")) for e in self.get("/api/events", token=self.dm).body], [("e-0", True), ("e-1", None)])

    def test_a_hero_on_the_other_side_goes_on_hearing_of_themselves(self):
        self.line_up(hero("c1", "ann", "Ann", side="enemy"), hero("c3", "bo", "Bo"), foe("c2", "Zorg 1"))
        for n, (who, said) in enumerate((("ann", {"target": "Ann", "amount": 3}), ("bo", {"target": "Ann", "amount": 3}),
                                         ("ann", {"target": "Ann", "amount": 3, "from": "Zorg 1"}))):
            self.post("/api/events", {"id": f"e-{n}", "type": "damage_taken", "characterId": who, "payload": said}, token=self.dm)
        self.assertEqual([e["id"] for e in self.get("/api/events", token=self.ann).body], ["e-0"])

    # ---- who laid it stays on the sheet, and is not sent -------------------

    ROWS = hero("c1", "ann", "Ann"), hero("c4", "bo", "Bo"), foe("c2", "Zorg 1"), foe("c3", "Zorg 2")
    HELD = {"concentrating": "Bane", "concentrationId": "k-1"}
    UNSAID = {"name": "the DM", "dm": True}

    def heroes(self, **more):
        for who, name in (("ann", "Ann"), ("bo", "Bo")):
            self.sandbox.write_record("characters", who, {"id": who, "name": name, "hp": {"current": 5, "max": 20}, "effects": [],
                                                          "classes": [{"class": "cleric", "level": 3}], **more})

    def give(self, act, key, by, to="ann", **more):
        res = self.post("/api/give", {"do": "give", "act": act, "key": key, "by": by, "to": [{"hero": to}], **more}, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def nobody_named(self, why, words=rb'Zorg|Quill|"c[23]"|unmet'):
        for token in (self.ann, self.bo, None):
            for path in ("/api/characters", "/api/characters/ann", "/api/characters?whole=1", "/api/characters/ann?as=p-dm",
                         "/api/events", "/api/events?limit=0", "/api/events?type=effect_ended", "/api/changes?since=0", AT):
                raw = self.get(path, token=token).raw
                self.assertIsNone(re.search(words, raw), (why, path, raw))
        raw = self.get("/api/events?as=p-everybody", token=self.dm).raw + self.get("/api/characters/ann?as=p-ann", token=self.dm).raw
        self.assertIsNone(re.search(words, raw), (why, raw))

    def test_a_sheet_from_before_the_table_names_nobody_from_its_first_moment(self):
        self.heroes()
        self.closed()
        self.give("act-one-solo", "foresight", "c2", fight=lined(*self.ROWS))
        self.open()
        self.nobody_named("no fight was sent yet")
        self.line_up(*self.ROWS[:2], self.ROWS[3])
        self.nobody_named("the foe is gone")
        self.line_up(*self.ROWS[:2], self.ROWS[3], started=True, round=1, fightId="f-1")
        self.assertEqual(self.on_ann()[0]["from"], self.UNSAID, "whom they never met")
        self.assertEqual(self.on_ann(self.dm)[0]["from"]["name"], "Zorg 1", "the DM knows")

    def test_what_ended_before_the_table_opened_names_nobody(self):
        day = {"id": "k", "name": "K", "active": True}
        alone = lined(*self.ROWS[:2], foe("c2", "Zorg 1", **self.HELD))
        self.closed()
        self.put("/api/campaigns/k", {**day, "day": 1})
        self.heroes(campaignId="k")
        self.give("act-one-solo", "bane", "c2", fight=alone)
        self.post("/api/give", {"do": "clock", "fight": lined(*self.ROWS), "was": alone})
        self.give("act-two-solo", "foresight", "c2", fight=alone)
        self.post("/api/give", {"do": "end", "act": "act-off-solo", "on": {"hero": "ann"}, "effect": "act-two-solo-0", "fight": None})
        self.give("act-three-solo", "foresight", "c3", fight=lined(*self.ROWS))
        self.put("/api/campaigns/k", {**day, "day": 4})
        ended = [(e["payload"]["from"], e["payload"]["why"]) for e in self.get("/api/events").body if e["type"] == "effect_ended"]
        self.assertEqual(ended, [("Zorg 1", "concentration"), ("Zorg 1", "hand"), ("Zorg 2", "day")], "whoever plays alone is told")
        self.open()
        self.nobody_named("solo lines")
        self.assertEqual([e["payload"].get("from") for e in self.get("/api/events", token=self.ann).body if e["type"].startswith("effect")], ["the DM"] * 6)

    def test_what_heroes_give_each_other_alone_is_theirs_to_read(self):
        self.heroes()
        self.closed()
        self.give("act-one-solo", "foresight", "bo", fight=lined(*self.ROWS))
        self.open()
        self.assertEqual([e["type"] for e in self.get("/api/events", token=self.ann).body], ["effect_given", "effect_gained"])
        self.assertEqual(self.on_ann()[0]["from"], {"name": "Bo", "hero": "bo"})

    def test_a_spell_of_a_foe_ends_before_the_start_too(self):
        held = foe("c2", "Zorg 1", **self.HELD)
        for n, (why, after) in enumerate((("dropped", self.ROWS), ("taken out", self.ROWS[:2]), ("put away", None), ("closed", None))):
            self.heroes()
            self.line_up(*self.ROWS[:2], held)
            self.give(f"act-bane-{n}", "bane", "c2")
            self.assertEqual([e["from"] for e in self.on_ann()], [self.UNSAID])
            self.assertNotIn("hold", self.on_ann()[0])
            if after:
                self.line_up(*after)
            elif why == "closed":
                self.closed()
            else:
                self.assertEqual(self.delete(AT, token=self.dm).status, 200)
            kept = json.loads((self.sandbox.data / "characters/ann.json").read_text())["effects"]
            self.assertEqual(kept, [], why)
            if why != "closed":
                self.nobody_named(why)

    def test_a_long_name_and_the_number_of_a_row_used_again(self):
        self.heroes()
        long = "Zorg " + "x" * 70
        self.line_up(*self.ROWS[:2], foe("c2", long), foe("c3", "Zorg 2"))
        for n, who in enumerate(("ann", "bo")):
            self.give(f"act-long-{n}", "foresight", "c2", who)
        self.give("act-weapon", "magic-weapon", "c3")
        self.post("/api/events", {"id": "e-1", "type": "damage_dealt", "characterId": "ann", "payload": {"target": long[:60], "amount": 1}}, token=self.dm)
        self.nobody_named("a long name")
        self.line_up(*self.ROWS[:2])
        rows = *self.ROWS[:2], foe("c3", "Quill")
        self.line_up(*rows)
        self.line_up(*rows, started=True, round=1, fightId="f-1")
        self.assertEqual([e["from"] for e in self.on_ann()], [self.UNSAID])

    def test_a_sheet_that_missed_the_start_is_told_with_the_next_turn(self):
        path = self.sandbox.data / "characters/ann.json"
        going = {"started": True, "round": 1, "fightId": "f-1"}
        for n, how in enumerate(("damaged at the start", "an old copy", "a stale page of the DM's")):
            self.heroes()
            self.delete(AT, token=self.dm)
            self.line_up(*self.ROWS)
            self.give(f"act-fore-{n}", "foresight", "c2")
            old, sheet = path.read_text(), self.get("/api/characters/ann", token=self.dm).body
            if how.startswith("damaged"):
                path.write_text("{bad")
            self.line_up(*self.ROWS, **going)
            if how.startswith("a stale"):
                self.assertEqual(self.put("/api/characters/ann", sheet, token=self.dm).status, 200)
            else:
                path.write_text(old)
            self.line_up(*self.ROWS, **{**going, "turn": 1})
            self.assertEqual(self.on_ann()[0]["from"], {"name": "Zorg 1", "row": "c2"}, how)

    def test_a_player_saves_the_sheet_as_they_were_sent_it(self):
        self.heroes()
        self.line_up(*self.ROWS[:2], foe("c2", "Zorg 1", **self.HELD))
        self.give("act-bane-1", "bane", "c2")
        self.give("act-fore-1", "foresight", "c2")
        kept = self.get("/api/characters/ann", token=self.dm).body["effects"]
        mine = self.get("/api/characters/ann", token=self.ann).body
        self.assertEqual(self.put("/api/characters/ann", {**mine, "notes": "hello"}, token=self.ann).status, 200)
        self.assertEqual(self.get("/api/characters/ann", token=self.dm).body["effects"], kept)
        fewer = [e for e in mine["effects"] if e["key"] == "bane"]
        res = self.put("/api/characters/ann?changed=effects", {"effects": fewer, "_was": {"effects": mine["effects"]}}, token=self.ann)
        self.assertEqual(res.status, 200, res.raw)
        self.assertEqual(res.body["record"]["effects"], fewer)
        self.assertEqual(self.get("/api/characters/ann", token=self.dm).body["effects"], [e for e in kept if e["key"] == "bane"])
        for forged in ({"name": "Zorg 1", "row": "c2"}, {"name": "x"}):
            res = self.put("/api/characters/ann", {**mine, "effects": [{**fewer[0], "from": forged}]}, token=self.ann)
            self.assertEqual(res.status, 403)
            self.assertNotIn(b"Zorg", res.raw)
        self.nobody_named("after the saves")

    def test_what_a_player_does_to_it_and_what_a_rest_ends_name_nobody(self):
        self.heroes()
        self.line_up(*self.ROWS)
        self.give("act-fore-1", "foresight", "c2")
        res = self.post("/api/give", {"do": "end", "act": "act-off-1", "on": {"hero": "ann"}, "effect": "act-fore-1-0"}, token=self.ann)
        self.assertEqual(res.status, 200, res.raw)
        # The DM's page rests a hero, after the foe was taken out.
        self.line_up(*self.ROWS[:2])
        self.post("/api/events", {"id": "e-1", "type": "effect_ended", "characterId": "ann", "unmet": ["giver"], "summary": "Hex, from Zorg 1",
                                  "payload": {"name": "Hex", "from": "Zorg 1", "why": "rest"}}, token=self.dm)
        self.nobody_named("lines")
        said = [e for e in self.get("/api/events", token=self.ann).body if e["type"] == "effect_ended"]
        self.assertEqual([(e["payload"]["from"], e["payload"]["why"]) for e in said], [("the DM", "hand"), ("the DM", "rest")])
        said = [e for e in self.get("/api/events", token=self.dm).body if e["type"] == "effect_ended"]
        self.assertEqual([e["payload"]["from"] for e in said], ["Zorg 1"] * 2)


class OnTheScreens(AtTheTable):
    WAITS = "The DM has not rolled initiative yet"
    TOLD = "Players do not see the foes yet"

    def rows(self, page):
        return page.locator(".order .c-who strong").all_inner_texts()

    def how_many(self):
        there = (self.sandbox.data / "encounters/current.json").exists()
        return len(self.disk("encounters", "current")["combatants"]) if there else 0

    def line_up(self, *rows, **more):
        res = self.request("PUT", AT, {**lined(*rows), **more}, token=self.dm)
        self.assertEqual(res.status, 200, res.body)

    def test_from_the_line_up_to_the_start_and_to_the_next_one(self):
        self.keep("custom-monsters", {"id": "zorg", "name": "Zorg", "ac": 13, "hp": 9, "cr": "1/4", "xp": 50, "abilities": {}, "actions": []})
        desk = self.open("dm-stage", role="dm", token=self.dm)
        kim, bo = self.open("table", token=self.kim), self.open("now", token=self.bo)
        add = desk.get_by_label("Monster name")
        add.wait_for()
        self.assertEqual(desk.get_by_text(self.TOLD).count(), 0, "nobody is lined up")

        def bring(n):
            desk.get_by_label("How many").first.fill(str(n))
            add.fill("Zorg")
            desk.click(".builder-found button:has-text('Zorg')")
        bring(2)
        desk.get_by_text(self.TOLD).wait_for()
        self.came(self.how_many, 2)
        kim.wait_for_timeout(900)
        for page in (kim, bo):
            self.assertNotIn("Zorg", page.locator("body").inner_text())
            self.assertNotIn("initiative yet", page.locator("body").inner_text())
        self.shows(kim, "No fight running", "main")
        desk.click("button:text-is('+ Kim Ironhand')")
        self.shows(kim, self.WAITS, "main")
        kim.click("[data-door='lined']")
        self.shows(kim, self.WAITS, ".action-sheet")
        self.assertEqual(self.rows(kim), ["Kim Ironhand - you"])
        self.assertIn("You can roll your own initiative now", kim.locator(".action-sheet").inner_text())
        said = kim.locator("body").inner_text()
        for words in ("Zorg", "enemy", "1 in the fight", "3 in the fight"):
            self.assertNotIn(words, said)
        kim.click(".action-sheet .sheet-act")
        self.assertIsNone(kim.query_selector(".moment-fight"))
        self.assertIn("players do not see this one yet", desk.locator("main .order").inner_text())
        self.assertNotIn("players see:", desk.locator("main .order").inner_text())
        # Their own roll, before the start, still gets to the desk.
        self.request("POST", "/api/events", {"id": "e-i", "type": "initiative", "characterId": "kim", "payload": {"total": 19}}, token=self.kim)
        self.came(lambda: [c.get("init") for c in self.disk("encounters", "current")["combatants"] if c["kind"] == "pc"], [19])

        desk.click("button:text-is('Roll initiative & start')")
        for page in (kim, bo):
            page.wait_for_selector(".moment-fight")
            self.assertIn("Zorg \u00d72", page.locator(".moment-fight").inner_text())
        self.until(kim, "() => location.hash === '#fight' && document.querySelectorAll('.room-one.is-foe').length === 2")
        self.assertEqual(desk.get_by_text(self.TOLD).count(), 0)

        desk.click("button:text-is('Clear')")
        self.shows(kim, "The fight is over.", "main")
        bring(3)
        self.came(self.how_many, 3)
        kim.wait_for_timeout(900)
        for page in (kim, bo):
            self.assertNotIn("Zorg", page.locator("body").inner_text())

    def test_a_foe_hit_before_the_table_opened_is_not_in_the_story_of_a_phone(self):
        self.assertEqual(self.request("POST", "/api/table/close", {}, token=self.dm).status, 200)
        desk = self.open("dm-stage", role="dm", token=None)
        desk.get_by_label("Monster name").wait_for()
        said = desk.evaluate("""async () => {
          const [r, ev] = await Promise.all([import('/modes/dm/runner.js'), import('/core/events.js')]);
          r.addCustom({ name: 'Zorg 1', hp: 9, ac: 12 });
          await ev.log('damage_dealt', { target: 'Zorg 1', amount: 4 }, { characterId: null });
          r.rollInitiative();
          await ev.log('damage_dealt', { target: 'Zorg 1', amount: 5 }, { characterId: null });
          return (await ev.query({ type: 'damage_dealt' })).map((e) => [e.payload.amount, e.unmet ?? null]);
        }""")
        self.assertEqual(said, [[4, True], [5, None]])

    def test_alone_a_foe_and_a_hero_give_and_only_the_foe_is_kept_back(self):
        self.assertEqual(self.request("POST", "/api/table/close", {}, token=self.dm).status, 200)
        desk = self.open("dm-stage", role="dm", token=None)
        desk.get_by_label("Monster name").wait_for()
        seen = desk.evaluate("""async () => {
          const [r, h, fx, ev, { db }] = await Promise.all(['/modes/dm/runner.js', '/core/hand.js', '/ui/components/effects.js',
            '/core/events.js', '/core/db.js'].map((x) => import(x)));
          r.addCustom({ name: 'Zorg 1', hp: 9, ac: 12 });
          const row = r.state.combatants[0].id;
          r.state.combatants.push({ id: 'c90', kind: 'pc', characterId: 'kim', side: 'ally', name: 'Kim Ironhand', hp: 9, hpMax: 9, conditions: [] },
            { id: 'c91', characterId: 'bo', side: 'ally', name: 'Bo', hp: 9, hpMax: 9, conditions: [] });
          const rows = { fight: r.state, keep() {} };
          await h.hand({ do: 'give', key: 'foresight', by: 'bo', to: [{ hero: 'kim' }] }, rows);
          await h.hand({ do: 'give', key: 'magic-weapon', by: row, to: [{ hero: 'kim' }] }, rows);
          const kim = await db.get('characters', 'kim');
          const over = fx.restOver('long');
          over.from(kim);
          await over.tell();
          return (await ev.query({})).filter((e) => e.type.startsWith('effect')).map((e) => [e.type, e.payload.from ?? null, e.unmet ?? null]);
        }""")
        self.assertIn(["effect_gained", "Zorg 1", "giver"], seen)
        self.assertIn(["effect_ended", "Zorg 1", "giver"], seen)
        self.assertEqual({(kind, why) for kind, who, why in seen if who != "Zorg 1"}, {("effect_given", None), ("effect_gained", None), ("effect_ended", None)})

    def test_looking_as_a_player_shows_what_the_player_sees(self):
        self.line_up(foe("c1", "Zorg 1"), hero("c2", "kim", "Kim Ironhand"))
        desk = self.open("dm-stage", role="dm", token=self.dm)
        self.shows(desk, "Zorg 1", "main")
        desk.click("[data-keep='look-as']")
        seen = desk.frame_locator(".look-as iframe").locator("main")
        seen.get_by_text(self.WAITS).first.wait_for()
        self.assertNotIn("Zorg", seen.inner_text())

    def test_a_save_asked_before_the_start_is_not_asked_again_after_it(self):
        call = {"id": "s-1", "ability": "dex", "dc": 13, "label": "Zorg breath", "showDc": False, "targets": ["c1", "c2"], "answers": {}}
        self.line_up(foe("c1", "Zorg 1"), hero("c2", "kim", "Kim Ironhand"), call=call)
        kim = self.open("pack", token=self.kim)
        kim.wait_for_selector(".card-up .save-ask")
        self.assertNotIn("Zorg", kim.locator("body").inner_text())
        kim.locator(".card-up input").fill("14")
        kim.click(".card-up button:text-is('Send')")
        gone = "() => ![...document.querySelectorAll('.save-ask input')].some((n) => n.getClientRects().length)"
        self.until(kim, gone)
        self.line_up(foe("c1", "Zorg 1"), hero("c2", "kim", "Kim Ironhand"), call=call, started=True, round=1, fightId="f-1")
        self.until(kim, "() => document.querySelector('.room-order')")
        kim.wait_for_timeout(400)
        self.assertTrue(kim.evaluate(gone))
        self.assertIn("sent to the DM", kim.locator("main").inner_text())


if __name__ == "__main__":
    unittest.main()
