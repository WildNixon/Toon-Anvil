"""Effects one hero lays on another: the door, the fight's clock, one act for several records (3.7)."""
from __future__ import annotations

import inspect
import json
import random
import shutil
import subprocess
import threading
import unittest
from unittest import mock

from tests._harness import ROOT, LiveServer, serve, table
import giving
import together
from tests.test_link import hero


def fighter(i, hid=None, **more):
    return {"id": f"c{i}", "name": hid or f"Goblin {i}", "kind": "pc" if hid else "monster",
            **({"characterId": hid} if hid else {}), "hp": 10, "hpMax": 10, "conditions": [], **more}


class Table(LiveServer):
    """Ann, Bob and Cid with a seat each, the DM, and a fight: goblin c1, Ann c2, Bob c3, goblin c4, Cid c5."""

    def setUp(self):
        super().setUp()
        for hid in ("ann", "bob", "cid", "eve"):
            self.sandbox.write_record("characters", hid, hero(hid, hid.title()))
        code = self.send("/api/table/open", {"name": "Dee"})
        self.dm = code["token"]
        self.seats = {}
        for hid in ("ann", "bob", "cid"):
            token = self.send("/api/table/join", {"code": code["code"], "name": hid.title()})["token"]
            self.send("/api/table/claim", {"characterId": hid}, token)
            self.seats[hid] = token
        serve._gave.clear()
        self.n = 0

    def call(self, method, path, body=None, token=None):
        out = self.request(method, path, body, token=token)
        return out.status, out.body

    def send(self, path, body, token=None, want=200):
        status, out = self.call("POST", path, body, token)
        self.assertEqual(status, want, out)
        return out

    def fight(self, round_=1, turn=1, **more):
        now = self.disk("encounters", "current") or {}
        body = {"id": "current", "fightId": "f-1", "started": True, "combatants": [
            fighter(1), fighter(2, "ann"), fighter(3, "bob"), fighter(4), fighter(5, "cid")],
            **{k: v for k, v in now.items() if k != "effects"}, "round": round_, "turn": turn, **more}
        status, out = self.call("PUT", "/api/encounters/current", body, self.dm)
        self.assertEqual(status, 200, out)

    def disk(self, kind, rid):
        path = serve.DATA / kind / f"{rid}.json"
        return json.loads(path.read_text("utf-8")) if path.exists() else None

    def change(self, hid, token=None, want=200, **fields):
        now = self.disk("characters", hid)
        status, out = self.call("PUT", f"/api/characters/{hid}?changed={','.join(fields)}",
                                {**now, **fields, "_was": {k: now.get(k) for k in fields}}, token or self.seats[hid])
        self.assertEqual(status, want, out)
        return out

    def give(self, by, key, *to, token=None, want=200, act=None, **more):
        self.n += 1
        return self.send("/api/give", {"act": act or f"act-{self.n:08d}", "do": "give", "key": key, "by": by,
                                       "to": [{"row": t} if t.startswith("c") and t[1:].isdigit() else {"hero": t} for t in to],
                                       **more}, token or self.seats.get(by) or self.dm, want)

    def on(self, hid, every=False):
        rec = self.disk("characters", hid)
        return [e["name"] for e in rec.get("effects") or [] if every or not e.get("over")]

    def bless(self, *to, **more):
        self.change("ann", concentration="Bless", concentrationId="b-1", concentrationLast=None)
        return self.give("ann", "bless", *to, **more)

    def lines(self, *types):
        path = serve.EVENT_LOG
        rows = [json.loads(x) for x in path.read_text("utf-8").splitlines()] if path.exists() else []
        return [(e["type"], e["characterId"], e["payload"]["name"]) for e in rows if e["type"] in types]


class Bless(Table):
    def test_from_a_player_to_two_others_in_a_fight_to_its_end(self):
        self.fight(1, 1)
        said = self.bless("bob", "cid")
        self.assertEqual((said["name"], said["to"]), ("Bless", ["Bob", "Cid"]))
        one = self.disk("characters", "bob")["effects"][0]
        self.assertEqual((one["from"], one["rules"], one["ends"]["round"], one["ends"]["of"], one["ends"]["when"]),
                         ({"name": "Ann", "hero": "ann"}, [{"type": "roll_die", "dice": "1d4", "on": "attack rolls and saving throws"}],
                          11, "c2", "start"))
        self.assertEqual(self.on("ann"), [], "only who was picked")
        self.fight(4, 2)
        self.assertEqual(giving.rounds_left(self.disk("encounters", "current"), one["ends"]), 7)
        self.fight(11, 0)
        self.assertEqual((self.on("bob"), self.lines("effect_ended")), (["Bless"], []))
        self.fight(11, 1)
        self.assertEqual((self.on("bob"), self.on("cid")), ([], []), "at the start of Ann's turn, ten rounds on")
        self.assertEqual(sorted(self.lines("effect_ended")), [("effect_ended", "bob", "Bless"), ("effect_ended", "cid", "Bless")])
        self.fight(11, 2)
        self.assertEqual(len(self.lines("effect_ended")), 2, "told once")
        self.fight(11, 0)
        self.assertEqual((self.on("bob"), len(self.lines("effect_back"))), (["Bless"], 2), "a turn taken back gives it back")

    def test_it_ends_with_her_concentration_and_comes_back_with_it(self):
        self.fight()
        self.bless("bob", "c4")
        last = {"id": "x", "on": "Bless", "why": "save", "due": [], "held": "b-1"}
        self.change("ann", concentration=None, concentrationId=None, concentrationLast=last)
        self.assertEqual((self.on("bob"), self.disk("encounters", "current")["effects"]["c4"][0]["over"]["why"]), ([], "concentration"))
        self.change("ann", concentration="Bless", concentrationId="b-1", concentrationLast=None)
        self.assertEqual(self.on("bob"), ["Bless"])
        self.assertNotIn("over", self.disk("encounters", "current")["effects"]["c4"][0])
        # Cast anew it is another Bless, and the old one is no more.
        self.change("ann", concentration="Bless", concentrationId="b-2", concentrationLast=None)
        self.change("ann", concentration="Haste", concentrationId="h-1", concentrationLast=None)
        self.assertEqual(self.on("bob", every=True), [])

    def test_after_the_fight_it_is_there_with_what_was_left(self):
        self.fight()
        self.bless("bob")
        self.fight(4, 2)
        self.assertEqual(self.call("DELETE", "/api/encounters/current", token=self.dm)[0], 200)
        one = self.disk("characters", "bob")["effects"][0]
        self.assertEqual((one["left"], one.get("ends")), (7, None))
        self.fight(1, 0, fightId="f-2")
        self.assertEqual(self.disk("characters", "bob")["effects"][0]["ends"]["round"], 8)

    def test_a_hero_who_is_stunned_by_it_lets_go(self):
        self.bless("bob")
        self.give(None, None, "ann", token=self.dm, own={"name": "Hold", "rules": [{"type": "condition", "condition": "Paralyzed"}]},
                  time={"rounds": 3})
        self.assertEqual((self.disk("characters", "ann")["concentration"], self.on("bob")), (None, []))


class Counting(Table):
    def test_aid_goes_without_healing_or_killing(self):
        for now, aided, after in ((28, 33, 28), (10, 15, 15), (0, 5, 5)):
            with self.subTest(now=now):
                self.change("bob", hp={"max": 28, "current": now, "temp": 0})
                self.give("ann", "aid", "bob")
                rec = self.disk("characters", "bob")
                self.assertEqual((rec["hp"]["max"], rec["hp"]["current"]), (33, aided))
                self.send("/api/give", {"act": f"take-{now:05d}", "do": "end", "on": {"hero": "bob"},
                                        "effect": rec["effects"][0]["id"]}, self.seats["bob"])
                rec = self.disk("characters", "bob")
                self.assertEqual((rec["hp"]["max"], rec["hp"]["current"], rec["effects"]), (28, after, []))

    def test_the_stronger_counts_once(self):
        self.give("ann", "aid", "bob")
        # A hero gives no more than their sheet has: Cid needs the slot.
        self.change("cid", classes=[{"class": "cleric", "level": 7}])
        self.give("cid", "aid", "bob", level=4)
        self.assertEqual(self.disk("characters", "bob")["hp"]["max"], 28 + 15)

    def test_a_turn_back_gives_back_what_was_lost_and_no_more(self):
        self.fight(1, 1)
        self.give(None, None, "bob", token=self.dm, own={"name": "Vigour", "rules": [{"type": "hp_max", "value": 6}]}, time={"rounds": 1})
        self.assertEqual(self.disk("characters", "bob")["hp"]["current"], 34)
        self.fight(2, 1)
        self.assertEqual(self.disk("characters", "bob")["hp"], {"max": 28, "current": 28, "temp": 0})
        self.fight(2, 0)
        self.assertEqual(self.disk("characters", "bob")["hp"], {"max": 34, "current": 34, "temp": 0})

    def test_after_haste_comes_a_turn_of_nothing(self):
        self.fight(1, 1)
        self.change("ann", concentration="Haste", concentrationId="h", classes=[{"class": "wizard", "level": 5}])
        self.give("ann", "haste", "bob")
        self.fight(3, 0)
        self.change("ann", concentration=None, concentrationId=None, concentrationLast={"id": "1", "on": "Haste", "held": "h", "why": "save"})
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.fight(3, 2)
        self.assertEqual(self.on("bob"), ["Worn out by Haste"], "until the end of his turn")
        self.fight(3, 3)
        self.assertEqual(self.on("bob"), [])

    def test_a_new_day_ends_hours_and_not_what_lasts(self):
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "day": 3})
        self.change("ann", token=self.dm, campaignId="camp")
        self.give("ann", "aid", "bob")
        self.give(None, None, "bob", token=self.dm, own={"name": "Curse", "rules": []})
        camp = {"id": "camp", "name": "Camp", "day": 4}
        self.assertEqual(self.call("PUT", "/api/campaigns/camp", camp, self.dm)[0], 200)
        self.assertEqual((self.on("bob"), self.disk("characters", "bob")["hp"]["max"]), (["Curse"], 28))


class WhoMay(Table):
    def test_what_a_player_cannot_ask_for(self):
        self.fight()
        self.bless("bob")
        ann, bob = self.seats["ann"], self.seats["bob"]
        own = {"name": "Mine", "rules": [{"type": "ac_bonus", "value": 5}]}
        for want, why, call in (
            (403, "for somebody else's hero", lambda w: self.give("ann", "aid", "bob", token=bob, want=w)),
            (400, "in nobody's name", lambda w: self.give(None, "aid", "bob", token=ann, want=w)),
            (403, "one they made up", lambda w: self.give("ann", None, "bob", own=own, want=w)),
            (404, "one that is not in the list", lambda w: self.give("ann", "godhood", "bob", want=w)),
            (404, "one that only follows another", lambda w: self.give("ann", "haste-ends", "bob", want=w)),
            (400, "a slot there is not", lambda w: self.give("ann", "aid", "bob", level=12, want=w)),
            (400, "a slot that is no number", lambda w: self.give("ann", "aid", "bob", level="9", want=w)),
            (400, "a die there is not", lambda w: self.give("ann", "bardic-inspiration", "bob", amount=20, want=w)),
            (400, "more than it is for", lambda w: self.give("ann", "bless", "cid", "ann", "c1", want=w)),
            (403, "its own time", lambda w: self.give("ann", "aid", "bob", time={"minutes": 9999}, want=w)),
            (403, "a harm to a hero", lambda w: self.give("ann", "bane", "bob", want=w)),
            (403, "a hero who is not at the table", lambda w: self.give("ann", "aid", "eve", want=w)),
            (404, "somebody who is nobody", lambda w: self.give("ann", "aid", "zed", want=w)),
            (409, "without concentrating on it", lambda w: self.give("cid", "bless", "bob", want=w)),
            (400, "to nobody", lambda w: self.give("ann", "aid", want=w)),
            (400, "with no id", lambda w: self.give("ann", "aid", "bob", act="x", want=w)),
        ):
            with self.subTest(why):
                call(want)
        for body in ([], "x", {"act": "act-junk01", "do": "give", "key": ["aid"], "by": {"a": 1}, "to": "bob"},
                     {"act": "act-junk02", "do": "give", "key": "aid", "by": "ann", "to": [{"hero": ["bob"]}]},
                     {"act": "act-junk03", "do": "end", "on": [], "effect": {}},
                     {"act": "../../table", "do": "give"}, {"act": "act-junk04", "do": "sell"}):
            with self.subTest(body=body):
                self.assertIn(self.call("POST", "/api/give", body, ann)[0], (400, 404, 409))
        self.assertEqual(self.on("bob"), ["Bless"])
        self.assertEqual(self.send("/api/give", {"do": "give"}, want=401)["needsJoin"], True)

    def test_their_own_page_may_end_one_and_not_make_one(self):
        self.give("ann", "aid", "bob")
        mine = self.disk("characters", "bob")["effects"]
        self.change("bob", want=403, effects=[{**mine[0], "rules": [{"type": "ac_bonus", "value": 9}]}])
        self.change("bob", want=403, effects=[*mine, {"id": "x", "name": "Mine", "rules": []}])
        self.change("bob", effects=[])

    def test_only_the_bearer_and_the_dm_take_it_off(self):
        self.give("ann", "aid", "bob")
        end = {"do": "end", "on": {"hero": "bob"}, "effect": self.disk("characters", "bob")["effects"][0]["id"]}
        self.send("/api/give", {**end, "act": "off-000001"}, self.seats["cid"], 403)
        self.send("/api/give", {**end, "act": "off-000002"}, self.dm)
        self.send("/api/give", {**end, "act": "off-000003"}, self.seats["bob"], 409)

    def test_the_dm_can_stop_it_and_the_dm_still_gives(self):
        self.send("/api/table/giving", {"open": False}, self.seats["ann"], 403)
        self.send("/api/table/giving", {"open": False}, self.dm)
        self.give("ann", "aid", "bob", want=403)
        self.give("ann", "aid", "ann")
        self.give(None, "aid", "bob", token=self.dm)

    def test_what_the_dm_makes_up_has_bounds(self):
        for rule in ({"type": "ac_bonus", "value": 1000}, {"type": "ac_bonus", "value": "2"}, {"type": "ac_bonus"}, {"type": "resource"},
                     {"type": ["ac_bonus"]}, {"type": "roll_die", "dice": "99d6", "on": "saves"}, {"type": "condition", "condition": "Dead"}, 7):
            with self.subTest(rule=rule):
                self.give(None, None, "bob", token=self.dm, own={"name": "Odd", "rules": [rule]}, want=400)
        self.give(None, None, "bob", "c1", token=self.dm, own={"name": "Weak", "rules": []}, time={"rounds": 2}, want=404)
        self.fight()
        self.give(None, None, "bob", "c1", token=self.dm, own={"name": "Weak", "rules": []}, time={"rounds": 0}, want=400)
        self.give(None, None, "bob", "c1", token=self.dm, own={"name": "Weak", "rules": [], "harm": True}, time={"rounds": 3})
        self.assertEqual(self.on("bob"), ["Weak"])

    def test_players_read_what_heroes_laid_on_a_foe_and_not_what_the_dm_did(self):
        self.fight()
        self.bless("bob", "c4")
        self.give(None, None, "c4", "c1", token=self.dm, own={"name": "Doomed", "says": "dies at dawn", "rules": []})
        seen = self.call("GET", "/api/encounters/current", token=self.seats["cid"])[1]
        self.assertEqual({k: [e["name"] for e in v] for k, v in seen["effects"].items()}, {"c4": ["Bless"]})
        self.assertNotIn("dawn", json.dumps(seen))
        self.assertEqual(len(self.call("GET", "/api/encounters/current", token=self.dm)[1]["effects"]["c4"]), 2)

    def test_not_thirty_one_in_a_minute(self):
        for _ in range(serve.GIVES_A_MINUTE):
            self.give("ann", "aid", "bob")
        self.give("ann", "aid", "bob", want=429)
        self.give("cid", "aid", "bob")

    def test_no_table_is_one_person_at_this_computer(self):
        self.send("/api/table/close", {}, self.dm)
        self.give("ann", "aid", "bob")
        fight = {"fightId": "f-9", "started": True, "round": 1, "turn": 0, "combatants": [fighter(1, "ann"), fighter(2, "bob")]}
        self.change("ann", concentration="Bless", concentrationId="b")
        self.give("ann", "bless", "bob", fight=fight)
        self.send("/api/give", {"do": "clock", "was": fight, "fight": {**fight, "round": 11}})
        self.assertEqual(self.on("bob"), ["Aid"])
        with mock.patch.object(serve.Handler, "_is_local", return_value=False):
            self.give("ann", "aid", "bob", want=403)


class OneAct(Table):
    def test_a_retry_gives_it_once(self):
        first = self.give("ann", "aid", "bob", act="act-same01")
        again = self.give("ann", "aid", "bob", act="act-same01")
        self.assertEqual((again.pop("again"), again), (True, first))
        self.give("cid", "aid", "bob", act="act-same01", want=409)
        self.assertEqual((self.on("bob"), self.disk("characters", "bob")["hp"]["max"]), (["Aid"], 33))
        self.assertEqual(self.lines("effect_given"), [("effect_given", "ann", "Aid")])

    def test_ten_retries_at_once(self):
        out = []
        go = [threading.Thread(target=lambda: out.append(self.give("ann", "aid", "bob", "cid", act="act-same02"))) for _ in range(10)]
        for t in go:
            t.start()
        for t in go:
            t.join()
        self.assertEqual((len(out), sum(1 for x in out if not x.get("again"))), (10, 1))
        self.assertEqual(len(self.lines("effect_gained")), 2)

    def test_both_or_neither_when_the_disk_fails(self):
        real, hits = table.write_whole, []

        def full(path, text, sync=True):
            if path.parent.name == "characters" and path.stem == "cid" and not hits:
                hits.append(path)
                raise OSError(28, "No space left on device")
            return real(path, text, sync)

        before = [self.disk("characters", h) for h in ("bob", "cid")]
        with mock.patch.object(together, "write_whole", full):
            self.give("ann", "aid", "bob", "cid", act="act-full01", want=500)
        self.assertEqual([self.disk("characters", h) for h in ("bob", "cid")], before)
        self.assertEqual(self.lines("effect_given"), [])
        self.give("ann", "aid", "bob", "cid", act="act-full01")
        self.assertEqual((self.on("bob"), self.on("cid")), (["Aid"], ["Aid"]))

    def test_the_server_stopped_between_the_two(self):
        class Killed(BaseException):
            pass

        def dies(path, text):
            if path.stem == "cid":
                raise Killed
            put(path, text)

        put = together._put
        heroes = {("characters", h): {**self.disk("characters", h), "swapped": True} for h in ("bob", "cid")}
        line = {"type": "effect_given", "characterId": "ann", "payload": {"name": "Swap"}}
        with mock.patch.object(together, "_put", dies), self.assertRaises(Killed), serve._write_lock:
            serve.change_together(table, None, "act-kill01", heroes, [line], {"ok": True, "done": 1})
        self.assertEqual([bool(self.disk("characters", h).get("swapped")) for h in ("bob", "cid")], [True, False])
        serve.finish_acts()
        self.assertEqual([bool(self.disk("characters", h).get("swapped")) for h in ("bob", "cid")], [True, True])
        serve.finish_acts()
        self.assertEqual(self.lines("effect_given"), [("effect_given", "ann", "Swap")])
        self.assertEqual(together.said_before(serve.DATA, "act-kill01", "here"), {"ok": True, "done": 1})

    def test_the_server_does_that_before_it_answers_anybody(self):
        said = inspect.getsource(serve.main)
        # The port first, so that a second start ends at once and touches nothing. Nobody is answered until it is done.
        self.assertLess(said.index("srv = Server("), said.index("finish_acts()"))
        self.assertLess(said.index("finish_acts()"), said.index("srv.serve_forever("))


class HelpWithATool(Table):
    """SRD 5.2.1, Help: "Choose one of your skill or tool proficiencies." The helper
    must be proficient with the tool; the server holds a player to that."""

    LOCKS = "tool-thieves-tools"

    def help(self, by, to, choice, **more):
        return self.give(by, "help", to, choice=choice, **more)

    def no(self, by, choice):
        said = self.help(by, "bob", choice, want=400)["error"]
        self.assertEqual(said, f"{by.title()} is not proficient with that tool.")

    def become(self, hid, **fields):
        self.change(hid, token=self.dm, **{"background": "", "choices": {}, "inventory": [], "customFeatures": [],
                                           "classes": [{"class": "fighter", "subclass": None, "level": 3}], **fields})

    def test_the_tool_of_a_class_and_the_few_of_a_second(self):
        self.no("ann", self.LOCKS)
        self.become("ann", classes=[{"class": "rogue", "subclass": None, "level": 3}])
        self.help("ann", "bob", self.LOCKS)
        (one,) = self.disk("characters", "bob")["effects"]
        self.assertEqual((one["name"], one["group"], one["from"]["hero"], one["says"], one["rules"]), (
            "Help: Thieves' Tools", "help:tool-thieves-tools", "ann", "Advantage on your next check with Thieves' Tools. That uses it up.",
            [{"type": "advantage_rule", "mode": "advantage", "on": "Thieves' Tools checks", "tool": "thieves-tools", "next": True}]))
        # A druid taken second teaches no kit, a rogue the lockpicks: "As a Multiclass Character" in the SRD.
        fighter = {"class": "fighter", "subclass": None, "level": 2}
        self.become("cid", classes=[fighter, {"class": "druid", "subclass": None, "level": 1}])
        self.no("cid", "tool-herbalism-kit")
        self.become("cid", classes=[fighter, {"class": "rogue", "subclass": None, "level": 1}])
        self.help("cid", "bob", self.LOCKS)
        self.become("cid", classes=[{"class": "rogue", "subclass": None, "level": 1}, {"class": "fighter", "subclass": None, "level": 2}])
        self.help("cid", "bob", self.LOCKS)
        # A skill is still asked as a skill, and what is no choice at all is refused as before.
        self.assertIn("not proficient in that skill", self.help("ann", "bob", "athletics", want=400)["error"])
        self.assertIn("not proficient in that skill", self.help("ann", "bob", "thieves-tools", want=400)["error"])
        # What the DM allows is the DM's to say.
        self.help("ann", "bob", "tool-lute", token=self.dm)

    def test_a_tool_to_choose_is_none_until_it_is_chosen(self):
        self.become("ann", classes=[{"class": "bard", "subclass": None, "level": 2}])      # "Choose 3 Musical Instruments"
        self.no("ann", "tool-lute")
        self.become("ann", classes=[{"class": "bard", "subclass": None, "level": 2}], choices={"tool-bard-1": "lute"})
        self.help("ann", "bob", "tool-lute")
        self.no("ann", "tool-drum")
        self.become("cid", background="soldier")                                           # "Choose one kind of Gaming Set"
        self.no("cid", "tool-dice")
        self.become("cid", background="soldier", choices={"tool-background-soldier": "dice"})
        self.help("cid", "bob", "tool-dice")

    def test_a_tool_from_a_background_a_thing_worn_or_a_feature(self):
        self.become("ann", background="criminal")
        self.help("ann", "bob", self.LOCKS)
        self.no("ann", "tool-forgery-kit")
        gloves = {"id": "g", "name": "Gloves of the Locksmith", "equipped": True, "effects": [
            {"type": "proficiency", "kind": "tool", "values": ["Thieves' Tools"]}, {"type": "proficiency", "kind": "skill", "values": ["Forgery Kit"]}]}
        self.become("cid", inventory=[{**gloves, "equipped": False}])
        self.no("cid", self.LOCKS)
        self.become("cid", inventory=[gloves])
        self.help("cid", "bob", self.LOCKS)
        self.no("cid", "tool-forgery-kit")                       # filed under skills: that is no tool proficiency here
        # Words alone give nothing on the sheet, so they give nothing here: only a rule does.
        self.become("cid", customFeatures=[{"name": "Brewer", "text": "You are proficient with Brewer\u2019s Supplies."}])
        self.no("cid", "tool-brewer-s-supplies")
        self.become("cid", customFeatures=[{"name": "Brewer", "text": "You are proficient with Brewer\u2019s Supplies.",
                                            "effects": [{"type": "proficiency", "kind": "tool", "values": ["Brewer\u2019s Supplies"]}]}])
        self.help("cid", "bob", "tool-brewer-s-supplies")
        self.no("cid", "tool-cook-s-utensils")
        self.sandbox.write_record("homebrew", "hb-smith", {"id": "hb-smith", "kind": "background", "name": "Smith of Ys",
                                                           "toolProficiency": "Smith's Tools"})
        self.no("cid", "tool-smith-s-tools")
        self.become("cid", background="hb-smith")
        self.help("cid", "bob", "tool-smith-s-tools")

    def test_what_a_player_writes_on_their_own_hero_at_the_table_gives_no_tool(self):
        """A player may fill a blank among the choices, tick a toggle and write a
        feature of their own while the forge is closed. None of that is a tool
        proficiency on the sheet, so none of it is one here."""
        self.become("ann")
        self.no("ann", self.LOCKS)
        for fields in ({"choices": {"zz-forged": "Thieves' Tools"}}, {"toggles": {"zz": "Thieves' Tools"}},
                       {"choices": {"tool-fighter": "Thieves' Tools"}}, {"choices": {"tool-rogue": "thieves-tools"}},
                       {"choices": {"feat:listed-1:pick-1": "Thieves' Tools"}},
                       {"choices": {"feat:fighter:4": "skilled", "feat:fighter:4:pick-1": "Thieves' Tools"}},      # a fighter of level 3 has no feat of level 4
                       {"choices": {"brew:own:knack": "Thieves' Tools"}},
                       {"customFeatures": [{"name": "x", "text": "I never touched thieves' tools"}]}):
            with self.subTest(fields=fields):
                self.change("ann", **fields)                   # with the player's own token: the server takes the save
                self.no("ann", self.LOCKS)
                self.become("ann")
        self.assertEqual(self.disk("characters", "bob").get("effects") or [], [])

    def test_a_tool_is_picked_only_where_the_book_asks_for_one(self):
        bard = [{"class": "bard", "subclass": None, "level": 2}]
        self.become("ann", classes=bard, choices={"tool-bard-4": "lute"})                  # "Choose 3 Musical Instruments": there is no fourth
        self.no("ann", "tool-lute")
        self.become("ann", classes=bard, choices={"tool-bard-3": "thieves-tools"})         # and Thieves' Tools are no instrument
        self.no("ann", self.LOCKS)
        self.become("ann", classes=bard, toggles={"tool-bard-3": "lute"})                  # the sheet reads a toggle of that name before the choice
        self.help("ann", "bob", "tool-lute")
        self.become("cid", background="soldier", choices={"tool-background-soldier": "thieves-tools"})
        self.no("cid", self.LOCKS)
        self.become("cid", background="soldier", choices={"tool-background-sage": "dice"})
        self.no("cid", "tool-dice")
        # Skilled: "three skills or tools", each of them a pick of that feat.
        self.become("cid", feats=["skilled"], choices={"feat:listed-1:pick-2": "Thieves' Tools"})
        self.help("cid", "bob", self.LOCKS, act="act-skill01")
        self.become("cid", feats=["skilled"], choices={"feat:listed-1:pick-4": "Thieves' Tools"})
        self.no("cid", self.LOCKS)
        self.become("cid", feats=["alert"], choices={"feat:listed-1:pick-1": "Thieves' Tools"})
        self.no("cid", self.LOCKS)
        self.become("cid", classes=[{"class": "fighter", "subclass": None, "level": 4}],
                    choices={"feat:fighter:4": "skilled", "feat:fighter:4:pick-1": "Thieves' Tools"})
        self.help("cid", "bob", self.LOCKS, act="act-skill02")

    def test_the_server_and_the_sheet_count_the_same_tools(self):
        """The server's bound against the page it bounds: derive() and may_use() on the same heroes."""
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        base = {"id": "h", "name": "H", "abilities": {a: 10 for a in ("str", "dex", "con", "int", "wis", "cha")}}
        fighter3, bard2 = [{"class": "fighter", "subclass": None, "level": 3}], [{"class": "bard", "subclass": None, "level": 2}]
        rule = [{"type": "proficiency", "kind": "tool", "values": ["Thieves' Tools"]}]
        heroes = {
            "plain": {"classes": fighter3},
            "rogue": {"classes": [{"class": "rogue", "subclass": None, "level": 1}]},
            "rogue second": {"classes": [*fighter3, {"class": "rogue", "subclass": None, "level": 1}]},
            "druid second": {"classes": [*fighter3, {"class": "druid", "subclass": None, "level": 1}]},
            "monk second": {"classes": [*fighter3, {"class": "monk", "subclass": None, "level": 1}], "choices": {"tool-monk": "lute"}},
            "bard second": {"classes": [*fighter3, *bard2], "choices": {"tool-bard": "lute"}},
            "bard second, a second pick": {"classes": [*fighter3, *bard2], "choices": {"tool-bard-1": "lute", "tool-bard-2": "drum"}},
            "bard second locks": {"classes": [*fighter3, *bard2], "choices": {"tool-bard": "thieves-tools"}},
            "bard twice": {"classes": [*bard2, *bard2], "choices": {"tool-bard": "lute"}},
            "druid": {"classes": [{"class": "druid", "subclass": None, "level": 1}]},
            "criminal": {"classes": fighter3, "background": "criminal"},
            "a key nobody asks": {"classes": fighter3, "choices": {"zz-forged": "Thieves' Tools"}},
            "a toggle": {"classes": fighter3, "toggles": {"zz": "Thieves' Tools"}},
            "words": {"classes": fighter3, "customFeatures": [{"name": "x", "text": "I never touched thieves' tools"}]},
            "a rule": {"classes": fighter3, "customFeatures": [{"name": "x", "text": "", "effects": rule}]},
            "bard lute": {"classes": bard2, "choices": {"tool-bard-1": "lute"}},
            "bard fourth": {"classes": bard2, "choices": {"tool-bard-4": "lute"}},
            "bard locks": {"classes": bard2, "choices": {"tool-bard-1": "thieves-tools"}},
            "soldier dice": {"classes": fighter3, "background": "soldier", "choices": {"tool-background-soldier": "dice"}},
            "soldier locks": {"classes": fighter3, "background": "soldier", "choices": {"tool-background-soldier": "thieves-tools"}},
            "skilled": {"classes": fighter3, "feats": ["skilled"], "choices": {"feat:listed-1:pick-1": "Thieves' Tools"}},
            "not skilled": {"classes": fighter3, "feats": ["alert"], "choices": {"feat:listed-1:pick-1": "Thieves' Tools"}},
            "a feat too early": {"classes": fighter3, "choices": {"feat:fighter:4": "skilled", "feat:fighter:4:pick-1": "Thieves' Tools"}},
            "a feat at four": {"classes": [{"class": "fighter", "subclass": None, "level": 4}],
                               "choices": {"feat:fighter:4": "skilled", "feat:fighter:4:pick-1": "Thieves' Tools"}},
            "worn": {"classes": fighter3, "inventory": [{"id": "g", "name": "Gloves of the Locksmith", "equipped": True, "effects": rule}]},
        }
        script = """
import { readFile } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
globalThis.fetch = async (u) => { const t = await readFile(fileURLToPath(String(u)), 'utf8'); return { ok: true, status: 200, json: async () => JSON.parse(t) }; };
const app = pathToFileURL(process.argv[1] + '/app/').href;
const read = async (f) => JSON.parse(await readFile(process.argv[1] + '/app/data/' + f, 'utf8'));
const { derive } = await import(app + 'core/derive.js');
const { slug } = await import(app + 'core/rules2024.js');
const sources = { equipment: await read('compendium/equipment.json'), srdEffects: await read('srd-effects.json'), homebrew: [] };
for (const n of ['classes', 'species', 'backgrounds', 'feats']) sources[n] = await read(`compendium/${n}.json`);
const heroes = JSON.parse(process.argv[2]);
console.log(JSON.stringify(Object.fromEntries(Object.entries(heroes).map(([k, h]) => [k, derive(h, sources).tools.map((t) => slug(t.name)).sort()]))));"""
        out = subprocess.run(["node", "--input-type=module", "-e", script, str(ROOT), json.dumps({k: {**base, **h} for k, h in heroes.items()})],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-600:])
        page = json.loads(out.stdout)
        tools = [c["tool"] for c in giving.catalogue()["help"]["choices"] if c.get("tool")]
        for name, h in heroes.items():
            with self.subTest(name):
                self.assertEqual(sorted(t for t in tools if giving.may_use({**base, **h}, t)), page[name])
        self.assertEqual((page["plain"], page["rogue"], page["skilled"], page["bard lute"]), ([], ["thieves-tools"], ["thieves-tools"], ["lute"]))
        self.assertEqual([page[k] for k in ("rogue second", "bard second", "druid second", "monk second", "bard second, a second pick")],
                         [["thieves-tools"], ["lute"], [], [], []])

    def test_every_tool_of_the_book_is_a_choice_and_no_other(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        script = """
import { readFile } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
globalThis.fetch = async (u) => { const t = await readFile(fileURLToPath(String(u)), 'utf8'); return { ok: true, status: 200, json: async () => JSON.parse(t) }; };
const app = pathToFileURL(process.argv[1] + '/app/').href;
const { toolNames } = await import(app + 'core/feats.js');
const { slug } = await import(app + 'core/rules2024.js');
const equipment = JSON.parse(await readFile(process.argv[1] + '/app/data/compendium/equipment.json', 'utf8'));
console.log(JSON.stringify(toolNames(equipment).map((n) => [n, slug(n)])));"""
        out = subprocess.run(["node", "--input-type=module", "-e", script, str(ROOT)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-600:])
        names = json.loads(out.stdout)
        self.assertEqual(len(names), 37)
        choices = giving.catalogue()["help"]["choices"]
        self.assertEqual([c for c in choices if c.get("tool")], [
            {"key": f"tool-{key}", "tool": key, "label": name, "group": f"help:tool-{key}",
             "says": f"Advantage on your next check with {name}. That uses it up.",
             "rules": [{"type": "advantage_rule", "mode": "advantage", "on": f"{name} checks", "tool": key, "next": True}]}
            for name, key in names])
        self.assertEqual(len([c for c in choices if not c.get("tool")]), 18)
        self.assertEqual(len({c["key"] for c in choices}), 55)
        self.assertEqual([giving._slug(name) for name, _ in names], [key for _, key in names], "the server finds a tool by the same name")


class AnAmountOfTheDms(Table):
    """What the DM makes up may hold one number: the total a hidden hero is found against."""

    HIDDEN = {"name": "Hidden", "says": "It takes a DC 18 Wisdom (Perception) check to find you.", "rules": [{"type": "condition", "condition": "Invisible"}]}

    def hide(self, amount, want=200, **more):
        return self.give(None, None, "bob", token=self.dm, own={**self.HIDDEN, "amount": amount, **more}, want=want)

    def test_a_whole_number_from_1_to_99(self):
        for amount in (0, 100, "18", 18.0, 18.5, True, [18], {"n": 18}, -3):
            with self.subTest(amount=amount):
                self.assertEqual(self.hide(amount, want=400)["error"], "One of its numbers cannot be that.")
        self.assertIsNone(self.disk("characters", "bob").get("effects"))
        for amount in (1, 99, 18):
            self.hide(amount)
        (one,) = [e for e in self.disk("characters", "bob")["effects"] if not e.get("over")]
        self.assertEqual((one["key"], one["name"], one["amount"], one["rules"]), ("own:hidden", "Hidden", 18, self.HIDDEN["rules"]))
        self.assertNotIn("one", one)

    def test_a_new_one_takes_the_place_of_the_old_also_when_it_is_lower(self):
        self.hide(22)
        self.hide(16)
        self.assertEqual([e["amount"] for e in self.disk("characters", "bob")["effects"] if not e.get("over")], [16])
        # One without a number has none, as before.
        self.give(None, None, "bob", token=self.dm, own=self.HIDDEN)
        self.assertEqual(["amount" in e for e in self.disk("characters", "bob")["effects"] if not e.get("over")], [False])

    def test_no_player_lays_one(self):
        self.give("ann", None, "bob", own={**self.HIDDEN, "amount": 18}, want=403)


class TwoLanguages(unittest.TestCase):
    """Without a server app/core/giving.js decides. It must decide the same."""

    def test_three_hundred_stories_end_alike(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        rng = random.Random(37)
        keys = [k for k, s in giving.catalogue().items() if not s.get("hidden")]
        stories = []
        for _ in range(300):
            fights = []
            rows = [fighter(1), fighter(2, "ann"), fighter(3, "bob"),
                    fighter(4, concentrating=rng.choice([None, "Bane"]), concentrationId="r1")]
            f = {"fightId": "f1", "started": True, "round": rng.randint(1, 3), "turn": rng.randint(0, 3), "combatants": rows}
            for _step in range(6):
                f = {**f, "round": max(1, f["round"] + rng.choice([-1, 0, 1, 1, 5])), "turn": rng.randint(0, 3)}
                if rng.random() < .1:
                    f = {**f, "combatants": rng.sample(rows, 3), "turn": rng.randint(0, 2)}
                fights.append(rng.choice([f, f, f, f, f, None, {**f, "fightId": "f2"}]))
            entries = []
            for i in range(rng.randint(1, 4)):
                key = rng.choice(keys)
                spec = giving.catalogue()[key]
                ask = {"level": min(9, (spec.get("level") or 0) + rng.randint(0, 2)) if spec.get("level") else 0}
                if spec.get("dice"):
                    ask["amount"] = rng.choice(spec["dice"])
                elif spec.get("amount"):
                    ask["amount"] = rng.randint(*spec["amount"])
                if spec.get("choices"):
                    ask["choice"] = rng.choice(spec["choices"])["key"]
                time = rng.choice([None, None, {"rounds": rng.randint(1, 4)}, {"turn": rng.choice(["start", "end"]), "of": rng.choice(["giver", "bearer", "this"])}])
                entries.append({"key": key, "ask": ask, "time": time, "id": f"e{i}", "day": 1,
                                "from": rng.choice([{"name": "Ann", "hero": "ann"}] * 3 + [{"name": "Cid", "hero": "cid"}, {"name": "Goblin", "row": "c1"}, {"name": "the DM", "dm": True}]),
                                "hold": rng.choice([None, {"by": "hero:ann", "id": "h1"}, {"by": "c1", "id": "h1"}, {"by": "hero:ann", "id": "h1", "spell": "X"},
                                                    {"by": "hero:ann", "id": "h1", "spell": "Z"}])})
            holds = [rng.choice([{"concentration": "X", "concentrationId": "h1"}] * 4 + [
                {"concentration": None, "concentrationLast": {"held": "h1"}}, {"concentration": "Y", "concentrationId": "h2"}]) for _ in range(6)]
            bob = {"id": "bob", "name": "Bob", "toggles": rng.choice([None, {"rage": "raging"}]),
                   "classes": [{"class": rng.choice(["barbarian", "fighter"]), "level": rng.choice([5, 16])}],
                   **rng.choice([{}, {"concentration": "Bless", "concentrationId": "own"}, {"concentration": "Fly", "concentrationId": "own",
                                      "concentrationClock": {"id": "own", "name": "Fly", "level": 4}}])}
            if rng.random() < .5:             # the same again, from anybody
                entries.append({**rng.choice(entries), "id": "again", "from": {"name": "Cid", "hero": "cid"}})
            stories.append({"bob": bob, "off": rng.choice(entries)["id"], "entries": entries, "fights": fights, "holds": holds, "hp": {"max": 20, "current": rng.randint(0, 20)},
                            "days": [rng.choice([None, 1, 1, 2]) for _ in range(6)], "timed": [rng.random() > .1 for _ in range(6)]})

        def told(st):
            hero, out, was = {**st["bob"], "hp": st["hp"]}, [], None
            for x in st["entries"]:
                e = giving._from_spec(x["key"], giving.catalogue()[x["key"]], x["ask"])
                e.update({"id": x["id"], "at": "", "day": x["day"], "from": x["from"]},
                         **({"time": x["time"]} if x["time"] else {}), **({"hold": x["hold"]} if x["hold"] else {}))
                gone = giving.ends_others(e, giving.catalogue()[x["key"]], {"hero:bob"})
                out.append([[gone(b, o) for b in ("hero:bob", "hero:cid") for o in hero.get("effects") or []] if gone else None])
                hero = giving.lay_on_hero(hero, e, st["fights"][0])
            for f, hold, day, timed in zip(st["fights"], st["holds"], st["days"], st["timed"]):
                heroes = {"ann": {"id": "ann", **hold}}
                now, lines = giving.settle_hero(hero, f, heroes.get, was, day, timed)
                hero = now or hero
                lain = giving.settle_rows({"c4": hero["effects"]}, f, heroes.get, was)
                held = [c.get("concentrating") for c in (giving.stop_rows({**f, "effects": lain}) if f else {}).get("combatants", [])]
                out.append([hero, lines, lain, held, [e["id"] for e in giving.counting(hero["effects"])], giving.rules_now(hero["effects"]),
                            giving.conditions_now(hero["effects"])])
                was = f
            now, off = giving.without(hero, lambda e: e["id"] == st["off"], was)
            out.append([now, [e["id"] for e in off], giving.row_without(hero["effects"], st["off"], was, "c4")])
            return out

        js = """
          globalThis.fetch = async (u) => ({ ok: true, json: async () => JSON.parse(await (await import('node:fs')).promises.readFile(new URL(u), 'utf8')) });
          globalThis.location = { origin: '', hostname: 'localhost' };
          const g = await import(process.argv[1]);
          const all = await g.catalogue();
          const text = await new Promise((r) => { let s = ''; process.stdin.on('data', (d) => { s += d; }).on('end', () => r(s)); });
          process.stdout.write(JSON.stringify(JSON.parse(text).map((st) => {
            let hero = { ...st.bob, hp: st.hp }; let was = null; const out = [];
            for (const x of st.entries) {
              const e = { ...g.fromList(x.key, all[x.key], x.ask), id: x.id, at: '', day: x.day, from: x.from };
              if (x.time) e.time = x.time;
              if (x.hold) e.hold = x.hold;
              const gone = g.endsOthers(e, all[x.key], ['hero:bob']);
              out.push([gone ? ['hero:bob', 'hero:cid'].flatMap((b) => (hero.effects || []).map((o) => gone(b, o))) : null]);
              hero = g.layOnHero(hero, e, st.fights[0]);
            }
            st.fights.forEach((f, i) => {
              const heroes = (id) => (id === 'ann' ? { id, ...st.holds[i] } : undefined);
              const s = g.settleHero(hero, f, heroes, was, st.days[i], st.timed[i]);
              hero = s.hero || hero;
              const lain = g.settleRows({ c4: hero.effects }, f, heroes, was);
              const lost = f ? g.stopRows({ ...f, effects: lain }) : {};
              const held = (f?.combatants || []).map((c) => ({ ...c, ...lost[c.id] }).concentrating ?? null);
              out.push([hero, s.lines, lain, held, g.counting(hero.effects).map((e) => e.id), g.rulesNow(hero.effects), g.conditionsNow(hero.effects)]);
              was = f;
            });
            const { hero: now, off } = g.without(hero, (e) => e.id === st.off, was);
            out.push([now, off.map((e) => e.id), g.rowWithout(hero.effects, st.off, was, 'c4')]);
            return out;
          })));"""
        done = subprocess.run(["node", "--input-type=module", "-e", js, (ROOT / "app/core/giving.js").as_uri()],
                              input=json.dumps(stories), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        got = json.loads(done.stdout)
        self.assertEqual(len(got), len(stories))
        for i, (st, theirs) in enumerate(zip(stories, got)):
            self.assertEqual(told(st), theirs, f"story {i}")


if __name__ == "__main__":
    unittest.main()
