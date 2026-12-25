"""What the review of 3.7 found in the server: the journal of acts, who may be
whom in a trade, and what leaves the server.

Unfinished tests one act of two heroes, the trade and the Story against a disk
that fails, or a server that dies, at every single step of it.
"""
from __future__ import annotations

import errno
import io
import json
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import test_v37_trade as base
from tests.test_v37_trade import hero, sold
import serve
import table
import together
import trading

EFFECT = {"id": "x1", "key": "own:gift", "name": "Gift", "says": "", "from": {"name": "the DM", "dm": True}, "time": {},
          "rules": [{"type": "ac_bonus", "value": 1000}, {"type": "hp_max", "value": 5}]}
VEX = "[Baron Vex](people/npc-baron-vex)"


class Killed(BaseException):
    """The process is gone: nothing after this runs, no clean-up either."""


class Disk:
    """Counts each change of a file under data/, and breaks one of them.

    kill   the server dies there
    once   that one step fails
    full   from there on nothing new fits; renames and removals work
    held   from there on another program holds the file of that step
    dead   from there on nothing works
    """

    def __init__(self, how=None, at=0):
        self.how, self.at, self.n, self.held, self.over = how, at, 0, None, False
        self.steps = []

    def step(self, what, path):
        path = Path(path)
        if self.over or serve.DATA not in path.parents or "copies" in path.parts:
            return
        self.n += 1
        name = path.name.removesuffix(".tmp")
        self.steps.append(f"{what} {path.parent.name}/{name}")
        if self.n == self.at:
            self.held = name
        if not self.how or self.n < self.at:
            return
        if self.how == "kill":
            raise Killed
        if self.how == "once" and self.n == self.at or self.how == "dead" or self.how == "full" and what == "write":
            raise OSError(errno.ENOSPC, "No space left on device")
        if self.how == "held" and name == self.held and not (what == "write" and path.name.endswith(".tmp")):
            raise PermissionError(errno.EACCES, "in use")

    def __enter__(self):
        real_open, real_replace, real_unlink = Path.open, Path.replace, Path.unlink

        def opens(path, mode="r", *a, **kw):
            if set(mode) & set("wa+x"):
                self.step("write", path)
            return real_open(path, mode, *a, **kw)

        def replaces(path, to):
            self.step("rename", to)
            return real_replace(path, to)

        def unlinks(path, *a, **kw):
            self.step("remove", path)
            return real_unlink(path, *a, **kw)

        self.patches = [mock.patch.object(Path, "open", opens), mock.patch.object(Path, "replace", replaces),
                        mock.patch.object(Path, "unlink", unlinks), mock.patch.object(time, "sleep", lambda _: None)]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


class Unfinished(base.Table):
    """Ann's sword and 2 GP for Bob's lamp. Whatever breaks, wherever: it is
    done for both or for neither, and what is saved afterwards stays saved."""

    ACT = "act-break-01"

    def setUp(self):
        super().setUp()
        self.way("free")
        self.trade = self.offer("ann", "bob", sold(["sw"], gp=2), sold(["lamp"]))["id"]
        self.before = self.sum()
        self.kept = Path(tempfile.mkdtemp(prefix="toon-anvil-test-kept-"))
        self.addCleanup(shutil.rmtree, self.kept, True)
        shutil.copytree(serve.DATA, self.kept / "data")
        quiet = [mock.patch.object(threading, "excepthook", lambda *_: None), mock.patch("sys.stderr", io.StringIO())]
        for p in quiet:
            p.start()
            self.addCleanup(p.stop)

    def again(self):
        """The table as it was before the yes."""
        shutil.rmtree(serve.DATA)
        shutil.copytree(self.kept / "data", serve.DATA)
        together._left.clear()
        together._answers.clear()
        serve._gave.clear()
        self.saved, self.count, self.passed = {}, 0, False

    def yes(self):
        return self.call("POST", "/api/trade", {"act": self.ACT, "do": "yes", "trade": self.trade, "rev": 1}, self.seats["bob"])[0]

    def restart(self):
        together._left.clear()
        together._answers.clear()
        serve._readers.update(files=[], changed={}, count=0, notes=[])
        serve.finish_acts()

    def play(self):
        """The evening goes on. What is answered with 200 has to be there at the end."""
        for who in ("bob", "ann", "eve"):
            self.count += 1
            status, _ = self.call("PUT", f"/api/characters/{who}?changed=hp",
                                  {"hp": {"max": 10, "current": self.count % 9, "temp": self.count}}, self.dm)
            self.assertIn(status, (200, 500))
            if status == 200:
                self.saved[who] = self.count
        if self.disk("trades", self.trade)["state"] == "done" and not self.passed and "Moonblade" in self.has("bob")[0]:
            self.n += 1
            body = {"do": "offer", "from": "bob", "to": "cid", "give": sold(["sw"], gp=1), "want": {}}
            status, out = self.call("POST", "/api/trade", {"act": f"act-pass-{self.n:06d}", **body}, self.seats["bob"])
            if status == 200:
                self.passed = self.call("POST", "/api/trade", {"act": f"act-took-{self.n:06d}", "do": "yes", "trade": out["id"], "rev": 1},
                                        self.seats["cid"])[0] == 200

    def adds_up(self):
        self.assertEqual(self.sum(), self.before, "made or lost")
        done = self.disk("trades", self.trade)["state"] == "done"
        holds = [h for h in ("ann", "bob", "cid") if "Moonblade" in self.has(h)[0]]
        self.assertEqual(holds, [("cid" if self.passed else "bob") if done else "ann"])
        self.assertEqual("Lamp" in self.has("ann")[0], done)
        told = [e["id"] for e in self.lines() if e["id"].startswith(self.ACT)]
        self.assertEqual(told, [f"{self.ACT}-0", f"{self.ACT}-1"] if done else [])
        for who, n in self.saved.items():
            self.assertEqual(self.disk("characters", who)["hp"]["temp"], n, f"a save of {who} was undone")

    def ends_well(self):
        """All is well again: more saves, another start, and the phone asks once more."""
        self.play()
        self.adds_up()
        self.restart()
        self.adds_up()
        # An answer that did not fit on the disk is forgotten by the next start. Then the trade itself says so.
        self.assertIn(self.yes(), (200, 409) if self.disk("trades", self.trade)["state"] == "done" else (200,))
        self.assertEqual(self.disk("trades", self.trade)["state"], "done")
        self.play()
        self.restart()
        self.play()
        self.adds_up()
        self.assertTrue(self.passed)
        self.assertEqual(together._left, {})

    def lines(self):
        """A torn line stays in the log, and is no line."""
        return [e for e in serve.read_events(lambda e: e.get("type") == "traded", 0)]

    def steps(self):
        self.again()
        with Disk() as disk:
            self.assertEqual(self.yes(), 200)
        names = {s.split("/")[1] for s in disk.steps}
        self.assertLessEqual({f"{self.ACT}.json", "ann.json", "bob.json", f"{self.trade}.json", "events.jsonl"}, names)
        return disk.steps

    def test_a_step_fails_and_the_evening_goes_on(self):
        steps = self.steps()
        for how in ("once", "full", "held", "dead"):
            for at, name in enumerate(steps, 1):
                for then in ("play", "start", "play and start"):
                    with self.subTest(how=how, at=at, step=name, then=then):
                        self.again()
                        with Disk(how, at) as disk:
                            self.yes()
                            if "play" in then:
                                self.play()
                            if "start" in then:
                                self.restart()
                                self.play()
                            disk.over = True
                            self.ends_well()

    def test_what_is_said_is_so(self):
        """Told that it is done, it is; told that it was not saved, it is not."""
        for how in ("once", "full", "held", "dead"):
            for at, name in enumerate(self.steps(), 1):
                with self.subTest(how=how, at=at, step=name):
                    self.again()
                    with Disk(how, at) as disk:
                        said = self.yes()
                        disk.over = True
                        self.play()
                    self.assertEqual(self.disk("trades", self.trade)["state"], "done" if said == 200 else "open")

    def test_the_server_dies_and_the_next_start_is_no_better(self):
        for at in range(1, len(self.steps()) + 1):
            self.again()
            with Disk("kill", at):
                self.assertIsNone(self.yes())
            half = Path(tempfile.mkdtemp(prefix="toon-anvil-test-half-"))
            self.addCleanup(shutil.rmtree, half, True)
            shutil.copytree(serve.DATA, half / "data")
            with Disk() as start:
                self.restart()
            self.ends_well()
            for how in ("kill", "once", "full", "held", "dead"):
                for m, name in enumerate(start.steps, 1):
                    with self.subTest(died=at, how=how, at=m, step=name):
                        self.again()
                        shutil.rmtree(serve.DATA)
                        shutil.copytree(half / "data", serve.DATA)
                        with Disk(how, m) as disk:
                            try:
                                self.restart()
                                self.play()
                            except Killed:
                                pass
                            disk.over = True
                            if how == "kill":
                                self.restart()
                            self.ends_well()

    def test_half_a_line_in_the_story(self):
        real = serve.append_events

        def dies(events):
            data = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events).encode()
            with serve.EVENT_LOG.open("ab") as fh:
                fh.write(data[:self.cut(data)])
            raise Killed

        for self.cut in (lambda d: 0, lambda d: 40, lambda d: d.index(b"\n") + 1, lambda d: d.index(b"\n") + 30, len):
            self.again()
            with mock.patch.object(serve, "append_events", dies):
                self.assertIsNone(self.yes())
            self.assertIs(serve.append_events, real)
            self.restart()
            self.ends_well()

    def test_a_hand_in_the_folder_after_a_power_cut(self):
        """One of the files is neither as it was nor as it was to be. Nothing is made of the rest."""
        self.again()
        with Disk("kill", self.steps().index("write characters/ann.json") + 1) as disk:
            self.again()
            self.yes()
            disk.over = True
        bob = self.disk("characters", "bob")
        self.sandbox.write_record("characters", "bob", {**bob, "name": "Robert"})
        self.restart()
        self.assertEqual((self.sum(), self.disk("characters", "bob")["name"]), (self.before, "Robert"))
        self.assertEqual(self.disk("trades", self.trade)["state"], "open")
        self.assertEqual(self.yes(), 200)

    def test_every_route_that_writes_ends_it_first(self):
        """The first hero is written, the second is not, and the first cannot be put back."""
        self.sandbox.write_record("encounters", "current", {"id": "current", "combatants": []})
        shutil.rmtree(self.kept / "data")
        shutil.copytree(serve.DATA, self.kept / "data")
        day = serve.day_of(time.time())
        ann = {**hero("ann"), "note": "copied"}
        fulls = self.steps().index("write characters/bob.json") + 1
        dm = lambda *a: self.call(*a, self.dm)
        for name, go, gone in (
                ("a whole save", lambda: dm("PUT", "/api/characters/ann", {**self.disk("characters", "ann"), "inventory": HEROES["ann"]["inventory"],
                                                                         "currency": HEROES["ann"]["currency"]}), ()),
                ("one field", lambda: dm("PUT", "/api/characters/ann?changed=hp", {"hp": {"current": 2}}), ()),
                ("a delete", lambda: dm("DELETE", "/api/characters/ann", None), ("ann",)),
                ("a claim", lambda: dm("POST", "/api/table/claim", {"characterId": "ann"}), ()),
                ("a daily copy", lambda: dm("POST", "/api/copies/restore", {"kind": "characters", "id": "ann", "day": day}), ()),
                ("closing the table", lambda: dm("POST", "/api/table/close", {}), ())):
            with self.subTest(name):
                self.again()
                self.sandbox.write_record("characters", "ann", {**self.disk("characters", "ann"), "ownerId": "p-old"})
                copies = serve.DATA / "copies" / day / "characters"
                copies.mkdir(parents=True, exist_ok=True)
                (copies / "ann.json").write_text(json.dumps(ann), "utf-8")
                with Disk("full", fulls) as disk:
                    self.assertEqual(self.yes(), 500)
                    self.assertNotEqual(self.sum(), self.before, "half of it is there")
                    self.assertEqual(go()[0], 500, "and nothing is saved on top of that")
                    disk.over = True
                    self.assertEqual(go()[0], 200)
                self.assertEqual(together._left, {})
                eve = {**self.disk("characters", "eve"), "note": "x"}
                self.call("PUT", "/api/characters/eve", eve, self.dm)
                for who in gone:
                    self.assertIsNone(self.disk("characters", who), "deleted, and it came back")
                    self.sandbox.write_record("characters", who, hero(who))
                self.assertEqual(self.sum(), self.before)
                self.restart()
                self.assertEqual(self.sum(), self.before)
                if name == "a daily copy":
                    self.assertEqual(self.disk("characters", "ann")["note"], "copied")


HEROES = base.HEROES


class WhoIsWho(base.Table):
    def join(self, name, want=200):
        return self.send("/api/table/join", {"code": json.loads(table.TABLE.read_text("utf-8"))["code"], "name": name}, want=want).get("token")

    def test_nobody_is_the_chest_or_the_dm(self):
        mal = self.join("Mal")
        for cid in ("chest", "dm", "Chest", "nobody-here", ":chest"):
            for token in (mal, self.dm):
                self.assertNotEqual(self.call("POST", "/api/table/claim", {"characterId": cid}, token)[0], 200, cid)
        for cid in ("chest", "dm", "DM", ":chest", ":dm"):
            for token in (mal, self.dm):
                self.assertEqual(self.call("PUT", f"/api/characters/{cid}?new=1", hero("eve"), token)[0], 400, cid)
        self.assertIsNone(serve.safe_id(trading.CHEST) or serve.safe_id(trading.DM))
        self.keeps = False
        self.ask("loot", "dm", items=[{"name": "Secret Crown"}])
        t = self.offer("ann", trading.CHEST, sold([("arr", 5)]))
        self.assertEqual((t["state"], self.call("GET", "/api/trades", token=mal)[1]), ("waiting", []))
        self.assertEqual(self.call("POST", "/api/trade", {"act": "mal-act-01", "do": "no", "trade": t["id"]}, mal)[0], 404)

    def test_a_seat_whose_hero_has_such_an_id_moves_nothing_of_the_dms(self):
        """From a file put there by hand: the word alone opens nothing."""
        self.sandbox.write_record("characters", "dm", hero("eve", inventory=[{"id": "g", "name": "Ruby", "qty": 1}], currency={"gp": 50}))
        data = json.loads(table.TABLE.read_text("utf-8"))
        next(p for p in data["profiles"].values() if p["name"] == "Pcid")["characterIds"].append("dm")
        table.TABLE.write_text(json.dumps(data), "utf-8")
        self.before = self.sum()
        t = self.offer("dm", "ann", sold(["g"], gp=50), sold(["sw"]), who="cid")
        t = self.ask("yes", "ann", trade=t["id"], rev=1)
        self.assertEqual(self.ask("approve", "dm", trade=t["id"], rev=t["rev"])["state"], "done")
        self.assertEqual((self.has("dm")[0], self.has("ann")[0]["Ruby"]), ({"Moonblade": 1}, 1))

    def test_an_act_asked_before_never_writes_over_a_trade(self):
        self.way("free")
        t = self.offer("ann", "bob", sold(["sw"]), act="act-original-1")
        self.ask("yes", "bob", trade=t["id"], rev=1)
        old = self.disk("trades", t["id"])
        for path in (serve.DATA / "acts").glob("*.json"):
            path.unlink()                                     # tidied, two days on
        self.offer("cid", "ann", sold(["gem"]), want=409, act="act-original-1")
        self.offer("ann", "bob", sold([("arr", 1)]), want=409, act="act-original-1")
        self.ask("loot", "dm", 409, act="act-original-1", items=[{"name": "Crown"}])
        self.assertEqual(self.disk("trades", t["id"]), old)
        (serve.DATA / "trades" / f"{t['id']}.json").write_text("{", "utf-8")
        self.offer("ann", "bob", sold([("arr", 1)]), want=409, act="act-original-1")

    def test_the_log_says_who_whatever_they_call_themselves(self):
        me = self.call("GET", "/api/table", token=self.seats["bob"])[1]["me"]
        for name in ("The DM", "the  dm", "DM", " Dungeon Master ", "\uff34\uff48\uff45 \uff24\uff2d"):
            self.join(name, want=403)
            self.assertEqual(self.call("PUT", f"/api/profiles/{me['id']}", {**me, "name": name}, self.seats["bob"])[0], 403, name)
            self.assertFalse(table.restyle_profile(me["id"], {"name": name})["profile"]["name"] == name.strip())
        self.assertTrue(self.join("Adam"))
        self.assertEqual(self.call("PUT", f"/api/profiles/{me['id']}", {**me, "name": "Pann"}, self.seats["bob"])[0], 200)
        t = self.offer("ann", "bob", sold(["sw"]))
        self.ask("no", "bob", trade=t["id"])
        kept = self.disk("trades", t["id"])
        self.assertEqual([(x["who"], x["hero"], x["what"]) for x in kept["log"]], [("Pann", "Ann", "offered"), ("Pann", "Bob", "refused")])
        self.assertEqual((kept["log"][1]["seat"], kept["endedBy"]), (me["id"], "Pann (Bob)"))
        t = self.offer("ann", "bob", sold(["sw"]))
        self.ask("refuse", "dm", trade=t["id"])
        self.assertEqual(self.disk("trades", t["id"])["endedBy"], "The DM")


class WhatLeaves(base.Table):
    def test_a_link_to_somebody_hidden_is_read_nowhere(self):
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Baron Vex", "shown": False})
        ann = self.disk("characters", "ann")
        ann["inventory"][0]["notes"] = f"Belonged to {VEX}"
        ann["inventory"].append({"id": "ring", "name": f"Ring of {VEX}", "qty": 1})
        self.sandbox.write_record("characters", "ann", ann)
        self.before = self.sum()
        said = [self.offer("bob", "ann", {}, sold([("ring", 3)]), want=409)]
        t = self.offer("ann", "bob", sold(["ring"]))
        said.append(self.call("GET", "/api/trades", token=self.seats["bob"])[1])
        self.sandbox.write_record("characters", "ann", {**ann, "inventory": ann["inventory"][:2]})
        t = self.ask("yes", "bob", trade=t["id"], rev=1)
        self.ask("approve", "dm", 409, trade=t["id"], rev=t["rev"])                     # gone, and named in it
        said.append(self.call("GET", f"/api/trades/{t['id']}", token=self.seats["ann"])[1])
        self.sandbox.write_record("characters", "ann", ann)
        self.way("free")
        body = {"act": "act-gone01", "do": "offer", "from": "ann", "to": "bob", "give": sold(["ring"])}
        t = self.send("/api/trade", body, self.seats["ann"])
        self.sandbox.write_record("characters", "ann", {**ann, "inventory": ann["inventory"][:2]})
        for _ in range(2):
            said.append(self.ask("yes", "bob", 409, act="act-gone02", trade=t["id"], rev=1))
        self.sandbox.write_record("characters", "ann", ann)
        t = self.offer("ann", "bob", sold(["sw"]))
        self.ask("refuse", "dm", trade=t["id"], note=f"{VEX} took it")
        said.append(self.call("GET", f"/api/trades/{t['id']}", token=self.seats["ann"])[1])
        self.offer("ann", trading.CHEST, sold(["sw"]))
        said.append(self.call("GET", "/api/chests", token=self.seats["cid"])[1])
        self.assertEqual(self.offer("ann", "bob", sold(["ring"]))["state"], "open")
        t = self.disk("trades", f"tr-act-{self.n:08d}")
        self.ask("yes", "bob", trade=t["id"], rev=1)
        said.append(self.call("GET", "/api/events?type=traded", token=self.seats["bob"])[1])
        text = json.dumps(said)
        self.assertEqual((text.count("Ring of ..."), text.count("Belonged to ..."), text.count("... took it")), (10, 1, 1), text)
        for word in ("npc-baron-vex", "Baron", "](people"):
            self.assertNotIn(word, text)
        self.assertIn("npc-baron-vex", json.dumps(self.call("GET", "/api/chests", token=self.dm)[1]))

    def test_a_person_out_of_an_adventure_names_no_book(self):
        known = {"id": "npc-1", "name": "Ireena", "shown": True, "campaignId": "camp", "disposition": 1, "firstMet": "2026-01-01", "where": "The quay",
                 "want": "Rest", "portrait": "data:image/png;base64,AA", "updatedAt": "2026-01-01T00:00:00+00:00"}
        self.sandbox.write_record("npcs", "npc-1", {**known, "notes": ["Stat block"], "adventure": "a1b2", "book": "curse-of-strahd", "made": "zz", "later": 1,
                                                    "ties": [{"id": "t", "to": {"kind": "people", "id": "npc-2"}}]})
        self.assertEqual(self.call("GET", "/api/npcs", token=self.seats["ann"])[1], [known])
        self.assertEqual(self.call("GET", "/api/npcs/npc-1", token=self.seats["ann"])[1], known)
        self.assertEqual(self.call("GET", "/api/npcs/npc-1", token=self.dm)[1]["book"], "curse-of-strahd")

    def test_of_trades_and_the_chest_only_what_is_on_the_list(self):
        self.keeps = False
        self.way("free")
        self.ask("loot", "dm", items=[{"name": "Orb", "rarity": "Rare", "book": "curse-of-strahd", "dmOnly": True, "plan": "cursed"}])
        chest = self.disk("chests", "camp")
        self.sandbox.write_record("chests", "camp", {**chest, "plan": "the DM's"})
        orb = chest["inventory"][0]["id"]
        seen = self.call("GET", "/api/chests/camp", token=self.seats["ann"])[1]
        self.assertEqual(seen, {"id": "camp", "campaignId": "camp", "currency": {}, "updatedAt": chest["updatedAt"],
                                "inventory": [{"id": orb, "name": "Orb", "rarity": "Rare", "qty": 1, "equipped": False}]})
        self.offer("ann", trading.CHEST, {}, sold([orb]))
        self.assertEqual(self.disk("characters", "ann")["inventory"][-1]["plan"], "cursed", "it is whole in the hero's pack")
        t = self.offer("ann", "bob", sold(["sw"]))
        kept = self.disk("trades", t["id"])
        kept["sides"][0].update(plan="x")
        kept["sides"][0]["items"][0].update(plan="x")
        self.sandbox.write_record("trades", t["id"], {**kept, "plan": "x"})
        seen = self.call("GET", f"/api/trades/{t['id']}", token=self.seats["bob"])[1]
        self.assertLessEqual(set(seen), {*trading.TRADE_FIELDS, "sides"})
        self.assertEqual(seen["sides"][0], {"hero": "ann", "name": "Ann", "coins": {}, "yes": True, "items": [
            {"id": "sw", "name": "Moonblade", "qty": 1, "attunement": True, "worn": True}]})

    def test_the_chest_of_another_campaign(self):
        self.way("free")
        self.sandbox.write_record("campaigns", "other", {"id": "other", "name": "Other"})
        self.sandbox.write_record("chests", "other", {"id": "other", "campaignId": "other", "inventory": [{"id": "orb", "name": "Orb", "qty": 1}],
                                                      "currency": {"gp": 900}})
        self.offer("ann", trading.CHEST, sold([("arr", 1)]))
        self.before = self.sum()
        ann = self.seats["ann"]
        self.assertEqual([c["id"] for c in self.call("GET", "/api/chests", token=ann)[1]], ["camp"])
        self.assertEqual(self.call("GET", "/api/chests/other", token=ann)[0], 404)
        self.assertEqual(len(self.call("GET", "/api/chests", token=self.dm)[1]), 2)
        self.assertEqual(self.call("PUT", "/api/characters/ann?changed=campaignId", {"campaignId": "other"}, ann)[0], 200)
        self.offer("ann", trading.CHEST, {}, sold(["orb"], gp=900), want=403)
        self.offer("ann", trading.CHEST, sold([("arr", 1)]), want=403)
        # Whatever is typed there in Build, and is no campaign, opens nothing and bars nothing.
        self.assertEqual(self.call("PUT", "/api/characters/ann?changed=campaignId", {"campaignId": "curse-of-strahd"}, ann)[0], 200)
        self.offer("ann", trading.CHEST, {}, sold(["orb"]), want=409)
        self.assertEqual(self.offer("ann", trading.CHEST, sold([("arr", 1)]))["state"], "done")
        self.assertEqual([i["name"] for i in self.disk("chests", "camp")["inventory"]], ["Arrow"] * 2)
        # At a table with no campaign it is the chest of none.
        self.send("/api/table/close", {}, self.dm)
        code = self.send("/api/table/open", {"name": "Dee"})
        ann = self.send("/api/table/join", {"code": code["code"], "name": "Ann"})["token"]
        self.send("/api/table/claim", {"characterId": "ann"}, ann)
        self.assertEqual(self.call("PUT", "/api/characters/ann?changed=campaignId", {"campaignId": "other"}, ann)[0], 200)
        self.assertEqual(self.call("GET", "/api/chests", token=ann)[1], [])
        self.seats["ann"] = ann
        self.offer("ann", trading.CHEST, {}, sold(["orb"]), want=409)
        self.assertEqual(self.offer("ann", trading.CHEST, sold([("arr", 1)]))["state"], "done")
        self.assertEqual(self.has("party", "chests")[0], {"Arrow": 1})

    def test_an_old_trade_with_another_campaigns_chest(self):
        t = self.offer("ann", trading.CHEST, sold([("arr", 1)]))
        self.ask("change", "dm", trade=t["id"], rev=1, sides={"ann": sold([("arr", 2)])})
        self.sandbox.write_record("campaigns", "other", {"id": "other", "name": "Other"})
        self.sandbox.write_record("trades", t["id"], {**self.disk("trades", t["id"]), "campaignId": "other"})
        self.way("free")
        self.ask("yes", "ann", 403, trade=t["id"], rev=2)
        self.ask("change", "ann", 403, trade=t["id"], rev=2, sides={"ann": sold([("arr", 1)])})
        # But it can be called off, or it would count among their open offers for good.
        self.assertEqual(self.ask("no", "ann", trade=t["id"])["state"], "off")

    def test_loot_goes_into_the_chest_the_table_has(self):
        """Whatever campaign the DM's page is looking at, or it would lie where nobody can open it."""
        self.keeps = False
        self.sandbox.write_record("campaigns", "other", {"id": "other", "name": "Other"})
        self.ask("loot", "dm", items=[{"name": "Crown"}], campaign="other")
        self.assertEqual((self.has("camp", "chests")[0], self.disk("chests", "other")), ({"Crown": 1}, None))
        self.send("/api/table/close", {}, self.dm)
        self.dm = None
        self.ask("loot", "dm", items=[{"name": "Orb"}], campaign="other")
        self.assertEqual(self.has("other", "chests")[0], {"Orb": 1}, "with no table it is the one that is named")
        code = self.send("/api/table/open", {"name": "Dee"})
        self.dm = code["token"]
        self.ask("loot", "dm", items=[{"name": "Bell"}], campaign="camp")
        self.assertEqual((self.has("party", "chests")[0], self.has("camp", "chests")[0]), ({"Bell": 1}, {"Crown": 1}))
        ann = self.send("/api/table/join", {"code": code["code"], "name": "Ann"})["token"]
        self.assertEqual([c["id"] for c in self.call("GET", "/api/chests", token=ann)[1]], ["party"])


class SmallerThings(base.Table):
    keeps = False

    def test_a_new_hero_comes_without_what_was_laid_on_them(self):
        ann = self.seats["ann"]
        new = hero("eve", effects=[EFFECT], hp={"max": 15, "current": 15, "temp": 0})
        for rid in ("ch-new", "ann"):
            if rid == "ann":
                self.assertEqual(self.call("DELETE", "/api/characters/ann", token=ann)[0], 200)
            self.assertEqual(self.call("PUT", f"/api/characters/{rid}?new=1", new, ann)[0], 200)
            self.assertEqual((self.disk("characters", rid)["effects"], self.disk("characters", rid)["hp"]["max"]), ([], 10))
        for n, junk in enumerate(("x", {"a": 1}, [7], [{"key": [], "rules": 3}], [{"rules": ["x"]}])):
            self.assertEqual(self.call("PUT", f"/api/characters/ch-{n}", hero("eve", effects=junk), ann)[0], 200, junk)
            self.assertEqual(self.disk("characters", f"ch-{n}")["effects"], [])
        self.assertFalse(table.may_write({"id": "p", "role": "player"}, "characters", "x", None, False, {"effects": [EFFECT]})[0])
        self.assertEqual(self.call("PUT", "/api/characters/ch-dm?new=1", new, self.dm)[0], 200)
        self.assertEqual(self.disk("characters", "ch-dm")["effects"], [EFFECT], "the DM puts a backup back")

    def test_nobody_writes_effects_into_anothers_story(self):
        def post(kind, who, whose):
            return self.call("POST", "/api/events", {"type": kind, "characterId": whose, "payload": {"name": "Bless", "from": "the DM"}}, self.seats[who])[0]
        for kind in ("effect_given", "effect_gained", "effect_back", "effect_ended"):
            self.assertEqual(post(kind, "cid", "bob"), 403, kind)
        self.assertEqual(post("effect_gained", "bob", "bob"), 403)
        self.assertEqual(post("effect_ended", "bob", "bob"), 200, "their own rest ended it")

    def test_no_giving_stays_for_the_next_evening(self):
        self.way("free")
        self.send("/api/table/giving", {"open": False}, self.dm)
        self.send("/api/table/close", {}, self.dm)
        for _ in range(2):                                    # and when one is opened over another
            dm = self.send("/api/table/open", {"name": "Dee", "campaignId": "camp"})["token"]
            now = self.call("GET", "/api/table", token=dm)[1]
            self.assertEqual((now["giving"], now["trading"]), (False, "free"))

    def test_a_purse_with_a_number_of_400_digits(self):
        self.sandbox.write_record("characters", "ann", hero("ann", currency={"gp": int("9" * 400)}))
        self.offer("bob", "ann", sold(["lamp"]), sold(gp=1), want=409)
        self.assertEqual(serve._clamp(int("9" * 400), 0, 1, .5), .5)

    def test_a_hero_without_a_purse(self):
        self.way("free")
        ann = self.disk("characters", "ann")
        ann.pop("currency")
        self.sandbox.write_record("characters", "ann", ann)
        self.assertEqual(self.swapped("bob", "ann", sold(gp=1))["state"], "done")
        self.assertEqual((self.has("ann")[1], self.has("bob")[1]), (100, 470))
        self.sandbox.write_record("characters", "ann", ann)
        self.assertEqual(self.swapped("ann", "bob", sold(["sw"]))["state"], "done")
        self.assertNotIn("currency", self.disk("characters", "ann"))

    def test_the_first_evenings_chest_has_a_copy(self):
        self.ask("loot", "dm", items=[{"name": "Crown"}], coins={"gp": 100})
        self.way("free")
        t = self.offer("ann", trading.CHEST, sold(["sw"]))
        path = serve.DATA / "chests" / "camp.json"
        path.write_text('{"id"', "utf-8")
        self.assertIn("daily copy", self.offer("ann", trading.CHEST, sold([("arr", 1)]), want=409)["error"])
        copies = {(c["kind"], c["id"]): c for c in self.call("GET", "/api/copies", token=self.dm)[1]["copies"]}
        day = copies["chests", "camp"]["days"][0]["day"]
        self.send("/api/copies/restore", {"kind": "chests", "id": "camp", "day": day}, self.dm)
        self.assertEqual(self.has("camp", "chests"), ({"Crown": 1}, 10000), "at most ten minutes old")
        self.assertTrue((serve.DATA / "copies" / day / "trades" / f"{t['id']}.json").exists())

    def test_a_fight_put_back_has_what_lay_on_its_rows(self):
        rows = [{"id": "c1", "kind": "monster", "name": "Goblin", "hp": 7, "hpMax": 7}]
        fight = {"id": "current", "started": True, "fightId": "f1", "round": 1, "turn": 0, "combatants": rows}
        lain = {"c1": [{**EFFECT, "rules": [], "ends": {"fight": "f1", "round": 6, "when": "start", "of": "c1", "place": 0}}]}
        path, put = "/api/encounters/current", lambda body, how="", who=self.dm: self.call("PUT", path + how, body, who)[0]
        self.assertEqual(put({**fight, "effects": lain}), 200)
        self.assertNotIn("effects", self.disk("encounters", "current"), "a page does not write them")
        self.assertEqual(put({**fight, "effects": lain}, "?restore=1"), 200)
        self.assertEqual(self.disk("encounters", "current")["effects"], lain)
        self.assertEqual(put({**fight, "turn": 0, "note": "x", "effects": {}}), 200)
        self.assertEqual(self.disk("encounters", "current")["effects"], lain, "and they are the server's again")
        self.assertEqual(put({**fight, "effects": lain}, "?restore=1", self.seats["ann"]), 403)
        for junk in ("x", [1], {"c1": "x"}, {"c1": [3]}):
            self.assertEqual(put({**fight, "effects": junk}, "?restore=1"), 200)
        self.send("/api/table/close", {}, self.dm)
        self.assertEqual(put({**fight, "effects": lain}, "?restore=1", None), 200)
        self.assertEqual(self.disk("encounters", "current")["effects"], lain)


if __name__ == "__main__":
    unittest.main()
