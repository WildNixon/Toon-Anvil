"""A talk at the server: what a phone may know of one, and what it may send.

A talk (`scenes`) holds what a person feels, the DC, what they object to and
have not said, and what would move them. All of that is the DM's. The tests
look for planted words in the raw bytes of every answer, on every route, by
every seat (docs/foundry/research/3.12-design.md, SOC-02 to SOC-05).

Run: python3 -m unittest tests.test_social
"""
from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import unittest
from unittest import mock

from tests._harness import LiveServer, ROOT, connectors, serve, table
from tests.test_private import Seated

SECRET = "WAXSEAL"
RULES = {k: v for name in ("social.json", "social-dm.json") if (ROOT / "app/data" / name).exists()
         for k, v in json.loads((ROOT / "app/data" / name).read_text(encoding="utf-8")).items()}
AT = "2026-12-24T10:00:00.000Z"
KEPT = re.compile(SECRET)


def person(**more):
    return {"id": "npc-maren", "name": "Maren", "shown": True, "campaignId": None, "disposition": 1, "want": "a fair price",
            "social": {"archetype": f"{SECRET}-type", "int": 12, "trust": 2, "respect": 0, "fear": 0, "affection": 0, "suspicion": 1,
                       "motivations": [{"id": "m1", "text": f"{SECRET} her brother", "approach": "appeal", "found": False}],
                       "pitfalls": [], "gates": [], "talks": [{"id": "scn-old", "at": AT}]}, **more}


def talk(state="live", **more):
    """One with a planted word in every place that is the DM's."""
    def inside(name, **kw):
        return {"name": name, "archetype": f"{SECRET}-type", "int": 17, "trust": 2, "respect": 1, "fear": 0, "affection": 0,
                "suspicion": 3, "start": 1, "reply": f"{SECRET}-reply",
                "motivations": [{"id": f"{SECRET}-m1", "text": "Her mill comes first", "approach": "appeal", "found": True},
                                {"id": "m2", "text": f"{SECRET} the debt", "approach": "bargain", "found": False}],
                "pitfalls": [{"id": "p1", "text": f"{SECRET} the fire", "approach": "threaten", "found": False}],
                "gates": [{"id": "g1", "axis": "trust", "at": 3, "text": f"{SECRET} the cellar", "open": False}], **kw}
    return {
        "id": "scn-abc", "campaignId": None, "title": "The mill at dusk", "state": state, "cast": ["npc-maren", "npc-vex"],
        "speaker": "npc-maren", "after": f"{SECRET} after", "liveAt": AT, "sessionId": f"{SECRET}-session",
        "interest": 4, "patience": 2, "flat": True, "simple": False, "showInterest": False, "helped": True,
        "objections": [{"id": f"{SECRET}-o1", "text": "Who pays for it?", "tags": [f"{SECRET}-money"], "shown": True, "answered": False},
                       {"id": "o2", "text": f"{SECRET} held back", "tags": ["law"], "shown": False, "answered": False},
                       {"id": "o3", "text": "And who guards it?", "tags": ["safety"], "shown": True, "answered": True}],
        "people": {"npc-maren": inside("Maren"), "npc-vex": inside(f"{SECRET} Vex")},
        "facts": [{"id": "f1", "kind": "slip", "text": f"{SECRET} a slip", "turn": 1}],
        "claims": [{"id": "c1", "npcId": "npc-maren", "text": f"{SECRET} a lie", "turn": 1, "caught": False}],
        "tokens": [{"id": "t-ann", "heroId": "ann", "kind": "prep", "text": "ANN bribed the clerk", "tags": [f"{SECRET}-tag"],
                    "answers": f"{SECRET}-o2", "sessionId": f"{SECRET}-s"},
                   {"id": "t-bo", "heroId": "bo", "kind": "evidence", "text": "BO has a letter"}],
        "heard": [{"id": "mv-ann", "heroId": "ann", "what": "done", "throw": "ANN-throw"},
                  {"id": "mv-bo", "heroId": "bo", "what": "passed", "throw": "BO-throw"}],
        "turns": [{"n": 1, "heroId": "ann", "token": {"id": "ANN-played", "kind": "secret", "text": "x"}, "moveId": "mv-ann",
                   "dc": 17, "text": f"{SECRET} turn"},
                  {"n": 2, "heroId": "bo", "token": {"id": "BO-played", "kind": "secret", "text": "x"}, "moveId": "mv-bo"}],
        "leans": {"ann": {"up": [f"{SECRET} lean"], "down": [], "off": [], "attitude": "hostile"}},
        "before": {"interest": 1, "speaker": f"{SECRET}-was"}, "rev": 7, "acts": [f"{SECRET}-act"],
        "due": {"rumour": f"{SECRET} rumour", "end": True}, "end": {"how": SECRET, "deal": 3}, "hint": f"{SECRET} new field", **more}


def move(i=1, hero="ann", scene="scn-abc", **said):
    payload = {"sceneId": scene, "approach": "appeal", "stance": "sincere", "find": None, "help": False, "skill": "persuasion",
               "bonus": 5, "dice": [12, 7], "total": None, "claim": None, "say": f"{hero} speaks {i}", "token": None,
               "lean": None, "added": None, "from": None, "throw": f"roll-{hero}-{i}", **said}
    return {"id": f"mv-{hero}-{i}", "ts": f"2026-12-24T10:01:{i:02d}.000Z", "type": "social_move", "characterId": hero, "payload": payload}


PREP = {"approach": "prepare", "stance": None, "find": None, "skill": None, "bonus": None, "dice": None, "help": None,
        "throw": None, "say": None, "token": {"kind": "prep", "text": "I read the ledger"}}


class Talks(Seated):
    def setUp(self):
        super().setUp()
        self.cy = self.sit("Cy", "cy")
        for hero in ("ann", "bo", "cy"):
            self.sandbox.write_record("characters", hero, {"id": hero, "name": hero.title()})
        self.file(person())
        self.file(person(id="npc-vex", name=f"{SECRET} Vex", shown=False))

    def file(self, rec, kind="npcs"):
        self.sandbox.write_record(kind, rec["id"], rec)

    def talk(self, state="live", **more):
        self.file(talk(state, **more), "scenes")

    def send(self, *events, token=None):
        return self.post("/api/events", list(events), token=token or self.ann)

    def taken(self, *events, token=None):
        res = self.send(*events, token=token)
        self.assertEqual(res.status, 200, res.raw)
        return res.body

    def moves(self, token):
        return [e["id"] for e in self.get("/api/events?type=social_move&limit=0", token=token).body]


class WhatAPhoneIsSent(Talks):
    ROUTES = ("/api/scenes", "/api/scenes/scn-abc", "/api/scenes/scn-nobody", "/api/npcs", "/api/npcs/npc-maren", "/api/npcs/npc-vex",
              "/api/campaigns", "/api/campaigns/camp-x", "/api/events", "/api/events?limit=0", "/api/events?cursor=", "/api/events?own=*",
              "/api/events?own=ann", "/api/events?type=social_turn,social_end,social_move,secret_used,rumour_heard",
              "/api/changes?since=0", "/api/pages", "/api/pages?whole=1", "/api/characters", "/api/copies", "/api/table",
              "/api/encounters", "/api/drawer", "/api/preps")

    def test_the_planted_words_are_nowhere(self):
        self.file({"id": "camp-x", "name": "X", "talks": {"f1": [f"{SECRET}-scene"]}, "factions": [
            {"id": "f1", "name": "The mill", "public": True, "standing": 1}]}, "campaigns")
        for state in ("ready", "live", "done"):
            self.talk(state)
            self.taken({"id": f"t-{state}", "ts": AT, "type": "social_turn", "payload": {"text": SECRET, "dc": 17}},
                       {"id": f"n-{state}", "ts": AT, "type": "social_end", "summary": SECRET, "payload": {
                           "sceneId": "scn-abc", "title": "The mill at dusk", "npcIds": [SECRET], "deal": 3, "how": SECRET, "turns": 9}},
                       token=self.dm)
            for seat, token in (("Ann", self.ann), ("Bo", self.bo), ("Cy", self.cy), ("no seat", None)):
                for path in self.ROUTES:
                    with self.subTest(state, seat=seat, path=path):
                        raw = self.get(path, token=token).raw.decode()
                        self.assertNotRegex(raw, KEPT)
                        self.assertNotRegex(raw, "npc-vex|social_turn|\"npcIds\"|\"deal\"")
        # And they are there to be found.
        self.assertRegex(self.get("/api/scenes", token=self.dm).raw.decode(), KEPT)
        self.assertRegex(self.get("/api/npcs", token=self.dm).raw.decode(), KEPT)

    LIST = {"id", "state", "title", "campaignId", "updatedAt", "liveAt", "cast", "patienceBand", "objections", "found", "helped",
            "simple", "tokens", "played", "heard", "interest"}

    def test_the_whole_of_it(self):
        self.talk(updatedAt=AT, campaignId=None)
        got = self.get("/api/scenes/scn-abc", token=self.ann).body
        self.assertEqual(got, {
            "id": "scn-abc", "state": "live", "title": "The mill at dusk", "updatedAt": AT, "liveAt": AT,
            "cast": [{"name": "Maren", "speaking": True}, {"name": "Someone", "speaking": False}], "patienceBand": "thin",
            "objections": [{"text": "Who pays for it?", "answered": False}, {"text": "And who guards it?", "answered": True}],
            "found": [{"kind": "motivation", "approach": "appeal", "text": "Her mill comes first"}],
            "helped": True, "simple": False, "tokens": [{"id": "t-ann", "kind": "prep", "text": "ANN bribed the clerk"}],
            "played": ["ANN-played"], "heard": [{"id": "mv-ann", "what": "done"}]})
        self.assertLessEqual(set(got), self.LIST)
        self.assertEqual(self.get("/api/scenes", token=self.ann).body, [got])
        # Of the others there is nothing: not what they hold, not what they sent.
        self.assertNotRegex(json.dumps(got), "BO|mv-bo")
        cy = self.get("/api/scenes/scn-abc", token=self.cy).body
        self.assertEqual((cy["tokens"], cy["played"], cy["heard"]), ([], [], []))

    def test_an_objection_held_back_leaves_no_gap(self):
        """The same answer with it and without it."""
        self.talk(updatedAt=AT)
        held = self.get("/api/scenes/scn-abc", token=self.ann).raw
        self.talk(updatedAt=AT, objections=[o for o in talk()["objections"] if o["shown"]])
        self.assertEqual(self.get("/api/scenes/scn-abc", token=self.ann).raw, held)

    def test_interest_only_after_a_plain_yes(self):
        for value, there in ((True, True), ("true", False), (1, False), (None, False), (False, False)):
            self.talk(showInterest=value)
            got = self.get("/api/scenes/scn-abc", token=self.ann).body
            self.assertEqual("interest" in got, there, value)
        self.talk(showInterest=True)
        self.assertEqual(self.get("/api/scenes/scn-abc", token=self.ann).body["interest"], 4)

    def test_the_patience_in_words(self):
        bands = []
        for n in range(6):
            self.talk(patience=n)
            bands.append(self.get("/api/scenes/scn-abc", token=self.ann).body["patienceBand"])
        self.assertEqual(bands, ["last", "last", "thin", "plenty", "plenty", "plenty"])

    def test_one_that_is_not_on_is_not_there(self):
        nobody = self.get("/api/scenes/scn-none", token=self.ann)
        for state in ("ready", "done", "LIVE", None):
            self.talk(state)
            for token in (self.ann, None):
                res = self.get("/api/scenes/scn-abc", token=token)
                self.assertEqual((res.status, res.raw), (404, nobody.raw), state)
                self.assertEqual(self.get("/api/scenes", token=token).body, [])
            self.assertEqual(self.get("/api/scenes/scn-abc", token=self.dm).status, 200)
        # Nor is one of another campaign's table.
        self.talk(campaignId="camp-other")
        self.assertEqual(self.get("/api/scenes", token=self.ann).body, [])
        self.talk()
        self.assertEqual(len(self.get("/api/scenes", token=self.ann).body), 1)
        self.assertEqual(self.get("/api/scenes", token=None).body, [], "a device with no seat")

    def test_with_the_table_closed_there_is_none(self):
        self.talk()
        self.assertFalse(table.live_here(talk(), {"open": False}))
        self.assertTrue(table.live_here(talk(), {"open": True, "campaignId": None}))
        self.assertFalse(table.live_here(talk(), {"open": True, "campaignId": "camp-x"}))
        self.assertTrue(table.live_here(talk(campaignId="camp-x"), {"open": True, "campaignId": "camp-x"}))

    def test_a_person_is_what_they_were(self):
        got = self.get("/api/npcs", token=None).body
        self.assertEqual([p["name"] for p in got], ["Maren"])
        self.assertLessEqual(set(got[0]), {*table.NPC_FIELDS, "ties"})

    def test_a_link_to_somebody_they_have_not_met(self):
        link = "[Baron Vex](people/npc-vex)"
        texts = talk()
        texts["objections"][0]["text"] = f"What does {link} say?"
        texts["people"]["npc-maren"]["motivations"][0]["text"] = f"She fears {link}"
        self.talk(title=f"With {link}", objections=texts["objections"], people=texts["people"])
        raw = self.get("/api/scenes/scn-abc", token=self.ann).raw.decode()
        self.assertNotRegex(raw, "Vex|npc-vex")
        self.assertIn("What does ", raw)
        self.assertIn("She fears ", raw)

    def test_a_broken_one_opens_for_the_dm_and_is_no_phones(self):
        for broken in ({"objections": 5}, {"people": [1]}, {"cast": "x"}, {"turns": {"a": 1}}, {"tokens": [3]}, {"heard": None}):
            self.talk(**broken)
            self.assertEqual(self.get("/api/scenes", token=self.dm).status, 200)
            res = self.get("/api/scenes", token=self.ann)
            self.assertEqual(res.status, 200, broken)
            self.assertNotRegex(res.raw.decode(), KEPT)
        (self.sandbox.data / "scenes/scn-abc.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.get("/api/scenes", token=self.ann).body, [])
        self.assertEqual(self.get("/api/scenes", token=self.dm).body[0]["_error"], "unreadable")

    def test_a_rumour_a_quest_is_built_on(self):
        self.file({"id": "q1", "name": "The mill", "kind": "quest", "state": "open", "shown": True, "told": ["state"], "parts": [],
                   "threads": [{"kind": "rumour", "key": "rumour:scn-abc"}]}, "pages")
        page, = self.get("/api/pages", token=self.ann).body
        self.assertEqual(page["threads"], [{"kind": "rumour", "key": "rumour:scn-abc"}])


class WhoSavesOne(Talks):
    def test_only_the_dm(self):
        for rules in (table.SHARED_KINDS, table.HIDES_WHOLE, serve.COPY_KINDS):
            self.assertIn("scenes", rules)
        self.talk()
        for token, status in ((self.ann, 403), (None, 401)):
            for path in ("/api/scenes/scn-abc", "/api/scenes/scn-none", "/api/scenes/scn-abc?changed=title"):
                self.assertEqual(self.put(path, talk(title="Mine"), token=token).status, status, path)
            self.assertEqual(self.delete("/api/scenes/scn-abc", token=token).status, status)
        self.assertEqual(self.get("/api/scenes/scn-abc", token=self.dm).body["title"], "The mill at dusk")
        self.assertEqual(self.put("/api/scenes/scn-abc?changed=title", {"id": "scn-abc", "title": "Dawn"}, token=self.dm).status, 200)
        self.assertEqual(self.get("/api/scenes/scn-abc", token=self.dm).body["interest"], 4)

    def test_what_cannot_be_read_is_not_saved(self):
        self.assertEqual(self.put("/api/scenes/scn-abc", talk(), token=self.dm).status, 200)
        for key, value in {"cast": "npc-maren", "objections": [{"text": 5}], "people": [], "interest": {}, "tokens": [None],
                           "turns": "x", "leans": {"ann": []}, "due": [], "title": 7, "acts": [1], "state": 1}.items():
            for query in ("", f"?changed={key}"):
                res = self.put(f"/api/scenes/scn-abc{query}", {**talk(), key: value}, token=self.dm)
                self.assertEqual((res.status, key in res.body["error"]), (400, True), (key, res.raw))
        for value in ("x", [], {"trust": "much ", "motivations": 5}, {"archetype": 4}):
            for query in ("", "?changed=social"):
                res = self.put(f"/api/npcs/npc-maren{query}", person(social=value), token=self.dm)
                self.assertEqual((res.status, "social" in res.body["error"]), (400, True), value)
        self.assertEqual(self.put("/api/npcs/npc-maren", person(), token=self.dm).status, 200)
        self.assertEqual(self.put("/api/npcs/npc-maren", {k: v for k, v in person().items() if k != "social"}, token=self.dm).status, 200)

    def test_two_steps_at_once_meet(self):
        """The second is refused with what is there, so it is worked out again."""
        self.talk(rev=1, interest=2)
        first = {**talk(rev=2, interest=3), "_was": {"rev": 1, "interest": 2}}
        self.assertEqual(self.put("/api/scenes/scn-abc?changed=rev,interest", first, token=self.dm).status, 200)
        other = {**talk(rev=2, patience=1), "_was": {"rev": 1, "patience": 2}}
        res = self.put("/api/scenes/scn-abc?changed=rev,patience", other, token=self.dm)
        self.assertEqual((res.status, res.body["record"]["interest"]), (409, 3))

    def test_its_copies_go_by_its_title_and_are_the_dms(self):
        self.put("/api/scenes/scn-abc", talk("ready"), token=self.dm)
        self.put("/api/scenes/scn-abc", talk("ready", title="Later"), token=self.dm)
        rows = [r for r in self.get("/api/copies", token=self.dm).body["copies"] if r["kind"] == "scenes"]
        self.assertEqual([r["name"] for r in rows], ["Later"])
        self.assertEqual(self.get("/api/copies", token=self.ann).status, 403)

    def test_the_rewording_stays_on_this_computer(self):
        job, = [c for c in connectors.catalogue()["capabilities"] if c["id"] == "social_cue"]
        self.assertEqual((job["contentClass"], job["providers"], job["forSeat"]), ("user", ["ollama"], "dm"))


class WhatIsHeard(Talks):
    def news(self, act, token):
        since = self.get("/api/changes?since=0", token=token).body["rev"]
        act()
        got = self.get(f"/api/changes?since={since}", token=token).body
        self.assertNotIn("unseen", json.dumps(got))
        return [(c["kind"], c["id"]) for c in got["changes"]]

    def save(self, state):
        return lambda: self.assertEqual(self.put("/api/scenes/scn-abc", talk(state), token=self.dm).status, 200)

    def test_a_phone_hears_of_one_that_is_on_and_of_no_other(self):
        heard, others, dms = [("scenes", "scn-abc")], [("pages", None)], [("scenes", "scn-abc")]
        gone = [("scenes", None)]
        away = lambda: self.assertEqual(self.delete("/api/scenes/scn-abc", token=self.dm).status, 200)  # noqa: E731
        for what, act, want in (("made", self.save("ready"), others), ("changed", self.save("ready"), others), ("taken away", away, others),
                                ("made again", self.save("ready"), others), ("opened", self.save("live"), heard),
                                ("a turn", self.save("live"), heard), ("put back", self.save("ready"), gone),
                                ("opened again", self.save("live"), heard), ("ended", self.save("done"), gone),
                                ("written down", self.save("done"), others), ("opened once more", self.save("live"), heard),
                                ("taken away while on", away, gone)):
            self.assertEqual(self.news(act, self.ann), want, what)
            self.assertEqual(self.get("/api/changes?since=0", token=self.dm).body["changes"][-1]["kind"], "scenes")
        self.assertEqual(self.news(self.save("live"), self.dm), dms)

    def test_a_move_is_announced_to_the_dm_alone(self):
        self.talk()
        self.assertEqual(self.news(lambda: self.taken(move(1)), self.bo), [("pages", None)])
        self.assertEqual(self.news(lambda: self.taken(move(2)), self.dm), [("scenes", "scn-abc")])

    def stream(self, token, query=""):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", f"/api/stream?since=0{query}", headers={"X-Toon-Token": token} if token else {})
        res = conn.getresponse()
        self.addCleanup(conn.close)

        def said():
            for _ in range(40):          # a word now and then that nothing changed keeps the line open for ever
                got = res.fp.readline()
                if got.startswith(b"data: "):
                    return json.loads(got[6:])
        return said

    def test_the_stream(self):
        """The DM's browser listens with no seat of its own."""
        phone, desk = self.stream(self.ann), self.stream(None)
        phone(), desk()
        for act, want in ((self.save("ready"), ("pages", None)), (self.save("live"), ("scenes", "scn-abc")),
                          (lambda: self.taken(move(1), token=self.ann), ("pages", None)), (self.save("done"), ("scenes", None))):
            act()
            self.assertEqual([(c["kind"], c["id"]) for c in phone()["changes"]], [want])
            # Read after each of them: what a reader has not heard yet may come to it in one piece.
            self.assertEqual([(c["kind"], c["id"]) for c in desk()["changes"]], [(want[0], None)], "no seat: it hears that a talk moved, and asks with its token")


class AMove(Talks):
    def setUp(self):
        super().setUp()
        self.talk()

    def test_an_honest_one_is_there_once_for_the_dm_and_for_whoever_sent_it(self):
        self.assertEqual(self.taken(move(1))["written"], 1)
        self.assertEqual((self.moves(self.dm), self.moves(self.ann), self.moves(self.bo), self.moves(None)),
                         (["mv-ann-1"], ["mv-ann-1"], [], []))
        # It is beside the Story: no list of the whole Story has it.
        for token in (self.dm, self.ann, self.bo):
            for path in ("/api/events", "/api/events?limit=0", "/api/events?cursor="):
                self.assertNotIn(b"mv-ann-1", self.get(path, token=token).raw, path)
        # A backup holds every line, and so does what comes out of one.
        self.assertIn(b"mv-ann-1", self.get("/api/events?own=*", token=self.dm).raw)
        self.assertNotIn(b"mv-ann-1", self.get("/api/events?own=*", token=self.bo).raw)

    def test_all_that_may_be_in_one(self):
        for i, said in enumerate((
                {}, {"approach": "probe", "skill": "insight", "find": "objection", "stance": "guarded"},
                {"approach": "deceive", "skill": "deception", "claim": "I am the reeve"},
                {"dice": None, "total": 23, "bonus": 0}, {"added": -3, "from": "Bane"}, {"help": True, "throw": None},
                {"lean": {"up": ["Enhance Ability"], "down": ["Poisoned"]}},
                {"token": {"id": "s1", "kind": "secret", "text": "Her brother"}}, PREP), 1):
            self.taken(move(i, **said))
        self.assertEqual(len(self.moves(self.dm)), 9)
        got = self.get("/api/events?type=social_move&limit=0", token=self.dm).body
        self.assertEqual(got[-1]["payload"]["token"], {"kind": "prep", "text": "I read the ledger"})

    def test_what_nobody_asked_for_is_left_out(self):
        odd = move(1, attitude="friendly", dc=3, summary=SECRET, token={"kind": "favour", "text": "F", "tags": [SECRET], "answers": SECRET})
        self.taken({**odd, "for": "party", "summary": SECRET, "extra": SECRET, "shown": True})
        line, = self.get("/api/events?type=social_move&limit=0", token=self.dm).body
        self.assertNotRegex(json.dumps(line), KEPT)
        self.assertEqual({"attitude", "dc"} & set(line["payload"]), set())

    REFUSED = (
        ({"approach": "charm"}, "that is no way to go about a talk"), ({"approach": None}, "that is no way to go about a talk"),
        ({"approach": ["appeal"]}, "that is no way to go about a talk"),
        ({"stance": "loud"}, "that is no manner to say it in"), ({"stance": None}, "that is no manner to say it in"),
        ({"approach": "probe", "skill": "insight"}, "that does not say what the Probe is after"),
        ({"find": "gate"}, "that does not say what the Probe is after"),
        ({"skill": "arcana"}, "that is not a skill for it"), ({"approach": "threaten"}, "that is not a skill for it"),
        ({"dice": [21, 1]}, "that is not a roll"), ({"dice": [12]}, "that is not a roll"), ({"dice": None}, "that is not a roll"),
        ({"dice": [True, 3]}, "that is not a roll"), ({"bonus": 31}, "that is not a roll"), ({"bonus": "5"}, "that is not a roll"),
        ({"total": 61}, "that is not a roll"), ({"total": 9.5}, "that is not a roll"), ({"added": 61}, "that is not a roll"),
        ({"token": {"kind": "bribe", "text": "x"}}, "that cannot be played in a talk"),
        ({"token": {"kind": "secret", "text": " "}}, "that cannot be played in a talk"),
        ({"token": {"kind": "secret", "text": "x" * 201}}, "that cannot be played in a talk"),
        ({"token": "secret"}, "that cannot be played in a talk"),
        ({"claim": "x" * 201}, "that is too long: 200 letters is the most"), ({"say": "x" * 201}, "that is too long: 200 letters is the most"),
        ({"from": 5}, "that is too long: 200 letters is the most"),
        ({"throw": "x" * 41}, "that does not say which throw it was"), ({"throw": " "}, "that does not say which throw it was"),
        ({"lean": {"up": ["x"] * 9, "down": []}}, "that does not say what helps or hinders the roll"),
        ({"lean": {"up": ["x"]}}, "that does not say what helps or hinders the roll"),
        ({"lean": {"up": ["x" * 61], "down": []}}, "that does not say what helps or hinders the roll"),
        ({**PREP, "token": None}, "write what you prepared"), ({**PREP, "token": {"kind": "secret", "text": "x"}}, "write what you prepared"),
        ({**PREP, "dice": [1, 2]}, "something prepared is not rolled for"), ({**PREP, "throw": "r"}, "something prepared is not rolled for"))

    def test_each_refusal_in_its_words(self):
        for said, why in self.REFUSED:
            res = self.send(move(1, **said))
            self.assertEqual((res.status, res.body["error"]), (403, why), said)
        self.assertEqual(self.moves(self.dm), [])

    def test_only_a_player_and_only_for_their_own_hero(self):
        for token, hero in ((self.ann, "bo"), (self.bo, "ann"), (self.dm, "ann"), (self.ann, "nobody")):
            self.assertEqual(self.send(move(1, hero), token=token).status, 403)
        self.assertEqual(self.post("/api/events", [move(1)]).status, 401)
        # Nor does a DM with a hero of their own: they have the panel.
        table.set_owner(table.whoami(self.dm)["id"], "cy")
        self.assertEqual(self.send(move(1, "cy"), token=self.dm).body["error"], "a move in a talk is from a player at the table")
        self.assertEqual(self.moves(self.dm), [])

    def test_a_talk_that_is_not_on_takes_none_and_says_no_more(self):
        said = set()
        for more, scene in (({"state": "ready"}, "scn-abc"), ({"state": "done"}, "scn-abc"), ({"campaignId": "camp-other"}, "scn-abc"),
                            ({}, "scn-none"), ({}, "../npcs/npc-vex"), ({}, 5), ({}, None)):
            self.talk(**more)
            res = self.send(move(1, scene=scene))
            self.assertEqual(res.status, 403, scene)
            if isinstance(scene, str) and "/" not in scene:
                said.add(res.raw)
        self.assertEqual(said, {json.dumps({"error": table.TALK_OVER}).encode()})

    def test_word_for_word_again_is_the_same_press(self):
        self.taken(move(1))
        self.assertEqual(self.taken(move(1))["written"], 0)
        res = self.send(move(1, say="something else"))
        self.assertEqual((res.status, res.body["error"]), (409, "that one was sent already"))
        # Also when the DM has used it since, and when the talk is over.
        for more in ({"heard": [{"id": "mv-ann-1", "heroId": "ann", "what": "done", "throw": "roll-ann-1"}]}, {"state": "done"}):
            self.talk(**more)
            self.assertEqual(self.taken(move(1))["written"], 0)
        self.assertEqual(self.moves(self.dm), ["mv-ann-1"])
        # Another hero may have made the same id: they are two.
        self.talk()
        self.taken({**move(1, "bo"), "id": "mv-ann-1"}, token=self.bo)
        self.assertEqual(self.moves(self.dm), ["mv-ann-1", "mv-ann-1"])

    def test_a_throw_that_was_used_is_not_used_again(self):
        self.taken(move(1))
        self.taken(move(2, throw="roll-ann-1"))          # changed before the DM looked
        self.talk(heard=[{"id": "mv-ann-2", "heroId": "ann", "what": "done", "throw": "roll-ann-1"}])
        res = self.send(move(3, throw="roll-ann-1"))
        self.assertEqual((res.status, res.body["error"]), (403, table.MOVE_USED))
        self.taken(move(3))
        self.taken(move(1, "bo", throw="roll-ann-1"), token=self.bo)
        self.talk(heard=[{"id": "mv-ann-2", "heroId": "ann", "what": "passed", "throw": "roll-ann-9"}])
        self.taken(move(4, throw="roll-ann-9"))

    def test_ten_at_a_time(self):
        for i in range(1, table.MOVES_WAITING + 1):
            self.taken(move(i))
        res = self.send(move(11))
        self.assertEqual((res.status, res.body["error"]), (429, table.MOVES_ENOUGH))
        self.taken(move(1), token=self.ann)
        self.taken(move(1, "bo"), token=self.bo)
        self.talk(heard=[{"id": "mv-ann-1", "heroId": "ann", "what": "passed", "throw": None}])
        self.taken(move(11))

    def test_together_with_other_lines_all_or_nothing(self):
        note = {"id": "j1", "ts": AT, "type": "journal", "characterId": "ann", "payload": {"text": "hm"}}
        self.assertEqual(self.send(note, move(1, dice=None)).status, 403)
        self.assertNotIn(b'"j1"', self.get("/api/events?limit=0", token=self.dm).raw)
        self.taken(note, move(1))

    def test_the_words_are_those_of_the_rules(self):
        path = ROOT / "app/data/social.json"
        if not path.exists():
            self.skipTest("the words of a talk are not here")
        words = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual({k: tuple(v["skills"]) for k, v in words["approaches"].items()}, table.APPROACH_SKILLS)
        self.assertEqual(set(words["stances"]), set(table.STANCES))
        self.assertEqual(set(words["tokens"]), set(table.TOKEN_KINDS))


class TheAppsOwnWords(Talks):
    """What a kind of person says, wants and will not hear is in the app's own files: the DM's half is the DM's."""
    DMS = "/data/social-dm.json"

    def test_a_player_is_not_given_the_dms_words(self):
        for who, token in (("a player", self.ann), ("nobody seated", None), ("a token that is none", "x" * 40)):
            for how in ("GET", "HEAD"):
                res = self.request(how, self.DMS, token=token)
                self.assertEqual(res.status, 404, f"{who}, {how}")
                self.assertNotIn(b"archetypes", res.raw, who)
                self.assertNotIn("ETag", res.headers, who)
        res = self.get(self.DMS, token=self.dm)
        self.assertEqual(res.status, 200)
        self.assertIn("keeper", res.body["archetypes"])

    def test_no_spelling_gets_round_it(self):
        self.assertTrue((ROOT / "app" / "data" / "social-dm.json").is_file())
        for path in (f"{self.DMS}?v=1", "/data/./social-dm.json", "//data/social-dm.json", "/data/social%2ddm.json", "/data/x/../social-dm.json",
                     "/data/%2e%2e/data/social-dm.json", "/DATA/SOCIAL-DM.JSON", "/data/social-dm.json.", "/data/social-dm.json/",
                     "/data/social-dm.json%20", "/data/", "/examples/../app/data/social-dm.json", "/samples/../app/data/social-dm.json",
                     "/library/../app/data/social-dm.json"):
            res = self.get(path, token=self.ann)
            self.assertNotIn(b"archetypes", res.raw, path)
            self.assertNotIn(b"oathkeeper", res.raw, path)
        self.assertEqual(self.get(self.DMS, token=self.ann, headers={"Range": "bytes=0-99"}).status, 404)

    def test_asking_whether_it_is_still_good_gets_nothing(self):
        mark = {"If-None-Match": self.get(self.DMS, token=self.dm).headers["ETag"]}
        self.assertEqual(self.get(self.DMS, token=self.dm, headers=mark).status, 304)
        self.assertEqual(self.get(self.DMS, token=self.ann, headers=mark).status, 404)

    def test_with_no_table_it_is_this_computers(self):
        self.assertEqual(self.get(self.DMS).status, 404, "a table is open: here too it takes the seat")
        self.post("/api/table/close", {}, token=self.dm)
        self.assertEqual(self.get(self.DMS).status, 200)
        with mock.patch.object(serve.Handler, "_is_local", lambda h: False):
            self.assertEqual(self.get(self.DMS).status, 404, "a phone that waits for the table")

    def test_what_everybody_gets_holds_no_kind_of_person(self):
        res = self.get("/data/social.json", token=self.ann)
        self.assertEqual(sorted(res.body), ["about", "approaches", "stances", "tokens", "v"])
        for kind in RULES["archetypes"].values():
            for said in (*kind["objections"], *kind["motivations"], *kind["pitfalls"]):
                self.assertNotIn(said["text"].encode(), res.raw)


class WhatItLeaves(Talks):
    def used(self, i, to, hero="ann"):
        return {"id": f"scn-abc:s{i}", "ts": AT, "type": "secret_used", "characterId": hero, "for": to,
                "payload": {"what": f"what {hero} knew {i}", "how": "Used in a talk", "threadKey": "k"}}

    def test_a_secret_that_was_played(self):
        self.taken(self.used(1, "dm"), self.used(2, "party"), token=self.dm)
        for token, want in ((self.ann, [1, 2]), (self.bo, [2]), (self.dm, [1, 2])):
            rows = self.get("/api/events?limit=0", token=token).body
            self.assertEqual([e["id"] for e in rows], [f"scn-abc:s{i}" for i in want])
        self.assertEqual(self.send(self.used(3, "me"), token=self.dm).status, 403)
        self.assertEqual(self.send(self.used(3, "party", "bo"), token=self.ann).status, 403)
        self.assertEqual(self.send(self.used(3, "party"), token=self.ann).status, 200, "a player's own, as ever")

    def test_no_player_writes_how_it_went(self):
        for kind in ("social_turn", "social_end", "rumour_heard"):
            ev = {"id": f"x-{kind}", "ts": AT, "type": kind, "payload": {"what": "x", "sceneId": "scn-abc"}}
            self.assertEqual(self.send(ev).status, 403, kind)
            self.assertEqual(self.send({**ev, "characterId": "ann"}).status, 403, kind)
            self.assertEqual(self.send(ev, token=self.dm).status, 200, kind)

    def test_no_player_writes_the_line_of_an_end_first(self):
        line = {"id": "scn-abc:r0", "ts": AT, "type": "npc_relationship", "characterId": None, "payload": {"name": "Maren", "delta": -3, "disposition": -4}}
        for forged in (line, {**line, "characterId": "ann"}):
            self.assertEqual(self.send(forged).status, 403)
        self.assertEqual(self.send({**line, "id": "ev-mine", "characterId": "ann"}).status, 200, "as Roleplay writes it")
        self.taken({**line, "payload": {"name": "Maren", "delta": 1, "disposition": 2}}, token=self.dm)
        rows = self.get("/api/events?limit=0&type=npc_relationship", token=self.bo).body
        self.assertEqual([(e["id"], e["payload"]["delta"]) for e in rows if e["id"] == "scn-abc:r0"], [("scn-abc:r0", 1)])

    def test_that_it_is_over_and_no_more(self):
        self.taken({"id": "scn-abc:end", "ts": AT, "type": "social_end", "summary": SECRET, "payload": {
            "sceneId": "scn-abc", "title": "The mill", "npcIds": ["npc-vex"], "deal": 3, "how": "party", "turns": 4}},
            {"id": "scn-abc:rumour", "ts": AT, "type": "rumour_heard", "payload": {"what": "Word is out", "threadKey": "rumour:scn-abc"}},
            token=self.dm)
        end, rumour = self.get("/api/events?limit=0", token=self.bo).body
        self.assertEqual(end["payload"], {"sceneId": "scn-abc", "title": "The mill"})
        self.assertNotIn("summary", end)
        self.assertEqual(rumour["payload"]["what"], "Word is out")

    def test_which_talks_moved_a_faction(self):
        self.file({"id": "camp-x", "name": "X", "talks": {"f1": ["scn-abc"]}}, "campaigns")
        self.assertNotIn("talks", self.get("/api/campaigns/camp-x", token=self.ann).body)
        self.assertIn("talks", self.get("/api/campaigns/camp-x", token=self.dm).body)


class TheTrial(LiveServer):
    """tools/cue_trial.mjs: "Say it another way", asked of a real model for a person to read."""

    KINDS = RULES["archetypes"]
    MOVES = RULES["moves"]

    def setUp(self):
        super().setUp()
        self.out = self.sandbox.dir / "out"
        self.asked = []
        self.up = True
        self.says = lambda n: {"response": f"Words {n}."}

        def post(url, payload, headers, timeout=0):
            self.asked.append((url, payload))
            return self.says(len(self.asked))
        for p in (mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: self.up and "/api/tags" in u for u in urls}),
                  mock.patch.object(connectors, "_post_json", post),
                  # What stands in a talk goes only to a model that the list names as one of this computer.
                  mock.patch.object(connectors, "_ollama_rows", lambda fresh=False: [{"name": "small/one:1b"}]),
                  mock.patch.dict(os.environ, {"OLLAMA_URL": "http://127.0.0.1:11434", "OLLAMA_MODEL": "small/one:1b", "ANTHROPIC_API_KEY": "k-paid"})):
            p.start()
            self.addCleanup(p.stop)

    def trial(self, *more):
        return subprocess.run(["node", "tools/cue_trial.mjs", "--server", f"http://127.0.0.1:{self.port}", "--out", str(self.out), *more],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)

    def nothing_written(self, run, *words):
        self.assertNotEqual(run.returncode, 0, run.stdout)
        for w in words:
            self.assertIn(w, run.stderr)
        self.assertNotIn(" at ", re.sub(r"[^\n]*Nothing was written\.", "", run.stderr), "a plain line and no stack")
        self.assertFalse(self.out.exists())

    def test_every_kind_of_person_and_every_reaction_is_asked_once(self):
        self.says = lambda n: ({"response": ""} if n == 2 else {"response": "Sure! 3 nods", "done_reason": "length"} if n == 3
                               else {"response": f"KEPT{chr(65 + n % 26)} looks away."})
        run = self.trial()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(len(self.asked), len(self.KINDS) * len(self.MOVES))
        self.assertEqual(len(self.asked), 48)
        self.assertEqual({u for u, _ in self.asked}, {"http://127.0.0.1:11434/api/generate"})
        prompts = [p["prompt"] for _, p in self.asked]
        self.assertEqual(len(set(prompts)), 48)
        for kind in self.KINDS.values():
            self.assertEqual(sum(f"a {kind['name'].lower()} in a talk" in p for p in prompts), 8, kind["name"])
        page = (self.out / "small-one-1b.md").read_text(encoding="utf-8")
        for want in ("small/one:1b", "Ollama ran on this computer", "Answers: 48", "With a fault: 2 of 48", "No words: 1", "A number in it: 1",
                     "An opening of its own: 1", "Stopped in the middle: 1", "KEPT", "Sure! 3 nods", "What was asked"):
            self.assertIn(want, page)
        for kind in self.KINDS.values():
            self.assertIn(kind["name"], page)
        for move in self.MOVES.values():
            self.assertEqual(page.count(f"**{move['name']}**"), 6)
        self.assertIn("small-one-1b.md", run.stdout)

    def test_a_model_that_only_thought_is_told_apart(self):
        """All its room went into thinking: no words, and not a line that stopped in the middle."""
        self.says = lambda n: ({"response": ""} if n == 1 else {"response": "He nods.", "done_reason": "length"} if n == 2
                               else {"response": "", "thinking": "Let me think", "done_reason": "length", "eval_count": 120})
        run = self.trial()
        self.assertEqual(run.returncode, 0, run.stderr)
        page = (self.out / "small-one-1b.md").read_text(encoding="utf-8")
        for want in ("No words: 1\n", "No words, its room was used up first: 46\n", "Stopped in the middle: 1.", "With a fault: 47 of 48",
                     "That is too many to name this model in the changelog (at most 4).\n"):
            self.assertIn(want, page)
        self.assertNotIn("read well too", page)

    def test_few_faults_still_leave_the_words_to_a_reader(self):
        self.says = lambda n: {"response": "He nods."}
        self.assertEqual(self.trial().returncode, 0)
        self.assertRegex(next(self.out.iterdir()).read_text(encoding="utf-8"), r"few enough to name this model in the changelog \(at most 4\), if the words read well too\.")

    def test_another_machine_is_not_sent_a_talk(self):
        with mock.patch.dict(os.environ, {"OLLAMA_URL": "http://10.0.0.9:11434"}):
            self.nothing_written(self.trial(), "Nothing was written.")
        self.assertEqual(self.asked, [], "it counts as leaving this computer")

    def test_the_trial_is_refused_without_a_local_model(self):
        self.up = False
        self.nothing_written(self.trial(), "No model on this computer answered. Start Ollama and pull a model, then run the trial again.")
        self.assertEqual(self.asked, [])

    def test_the_trial_stops_at_an_open_table(self):
        self.open_table()
        self.nothing_written(self.trial(), "A table is open. Close it, then run the trial.")
        self.assertEqual(self.asked, [])

    def test_it_stops_when_the_model_cannot_be_asked(self):
        def gone(_n):
            raise OSError("no such model")
        self.says = gone
        self.nothing_written(self.trial(), "Nothing was written.")
        self.assertEqual(len(self.asked), 1)

    def test_it_asks_no_server_but_one_on_this_computer(self):
        for far in ("http://10.0.0.9:7801", "https://example.com", "http://127.0.0.1.example.com", "nothing"):
            self.nothing_written(self.trial("--server", far), "on this computer")
        self.assertEqual(self.asked, [])

    def test_with_no_app_running_it_says_so(self):
        self.srv.server_close()
        self.nothing_written(self.trial("--server", "http://127.0.0.1:9"), "Start Toon Anvil first")


if __name__ == "__main__":
    unittest.main()
