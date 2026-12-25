"""What was found wrong with the effects heroes give each other, and stays right."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from unittest import mock

from tests._harness import ROOT, serve
from tests.test_link import hero
from tests.test_v37_given import Table
import giving


def read(name):
    return json.loads((ROOT / "app/data/compendium" / f"{name}.json").read_text("utf-8"))


SPELLS = {s["id"]: re.sub(r"\s+", " ", f"{s['text']} {s.get('higherLevel') or ''}".replace("’", "'")) for s in read("spells")}
GLOSSARY = re.sub(r"\s+", " ", json.dumps(read("glossary"), ensure_ascii=False).replace("’", "'"))
LAST = {"id": "x", "why": "save", "due": []}
PARALYZED = {"name": "Held", "rules": [{"type": "condition", "condition": "Paralyzed"}]}


def features():
    """{(class, name): (level, text)}"""
    out = {}
    for c in read("classes"):
        for f in [*c["features"], *(f for s in c["subclasses"] for f in s["features"])]:
            out.setdefault((c["id"], f["name"]), (f["level"], re.sub(r"\s+", " ", (f.get("text") or "").replace("’", "'"))))
        for kind in (c.get("options") or {}).values():
            for o in kind:
                need = re.search(r"Level (\d+)\+", o.get("prerequisite") or "")
                out.setdefault((c["id"], o["name"]), (int(need[1]) if need else 1, o.get("text") or ""))
    return out


class Rules(Table):
    def be(self, hid, **fields):
        self.change(hid, **fields)

    def holding(self, hid, spell, ident):
        self.change(hid, concentration=spell, concentrationId=ident, concentrationLast=None)

    def let_go(self, hid, spell, ident):
        self.change(hid, concentration=None, concentrationId=None, concentrationLast={**LAST, "on": spell, "held": ident})

    def row(self, rid):
        return next(c for c in self.disk("encounters", "current")["combatants"] if c["id"] == rid)

    def foe_holds(self, rid, spell, ident):
        rows = [{**c, "concentrating": spell, "concentrationId": ident} if c["id"] == rid else c
                for c in self.disk("encounters", "current")["combatants"]]
        self.fight(1, 1, combatants=rows)

    def end(self, on, eid, token=None, do="end", want=200):
        self.n += 1
        return self.send("/api/give", {"act": f"ends-{self.n:05d}", "do": do, "on": on, "effect": eid}, token or self.dm, want)

    def only(self, hid, name):
        return next(e for e in self.disk("characters", hid)["effects"] if e["name"] == name)


class NoActions(Rules):
    """Glossary, Incapacitated: "Your Concentration is broken." Rage: "it ends early if you ... have the Incapacitated condition"."""

    def test_the_text(self):
        self.assertIn("Your Concentration is broken", GLOSSARY)
        self.assertIn("Incapacitated", features()["barbarian", "Rage"][1])

    def test_a_foe_who_is_held_lets_go(self):
        for how in ("a player", "the DM"):
            with self.subTest(how):
                self.fight(1, 1, fightId=f"f-{how[-2:]}")
                self.foe_holds("c1", "Hold Person", f"g-{how}")
                self.give("c1", "hold-person", "bob", token=self.dm)
                self.assertEqual(self.on("bob"), ["Hold Person"])
                if how == "a player":
                    self.be("ann", classes=[{"class": "monk", "level": 5}])
                    self.give("ann", "stunning-strike", "c1", choice="stunned")
                else:
                    self.give(None, None, "c1", token=self.dm, own=PARALYZED)
                self.assertEqual((self.row("c1").get("concentrating"), self.on("bob")), (None, []))
                self.assertEqual(self.row("c1")["concentrationLast"]["held"], f"g-{how}", "and can say it still has it")

    def test_worn_out_by_haste_breaks_the_bearers_own_concentration(self):
        self.fight(1, 1)
        self.be("ann", classes=[{"class": "wizard", "level": 5}])
        self.holding("bob", "Bless", "b-9")
        self.give("bob", "bless", "cid")
        self.holding("ann", "Haste", "h-1")
        self.give("ann", "haste", "bob")
        self.let_go("ann", "Haste", "h-1")
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.assertEqual((self.disk("characters", "bob")["concentration"], self.on("cid")), (None, []))

    def test_a_held_barbarian_does_not_rage(self):
        for level, name, after in ((5, "Paralyzed", "calm"), (15, "Paralyzed", "raging"), (15, "Unconscious", "calm")):
            for spell in (None, "Bless"):
                with self.subTest(level=level, by=name, holds=spell):
                    self.be("bob", classes=[{"class": "barbarian", "level": level}], toggles={"rage": "raging"}, effects=[],
                            concentration=spell, concentrationId=spell and f"x-{level}{name}")
                    self.give(None, None, "bob", token=self.dm, own={"name": "Held", "rules": [{"type": "condition", "condition": name}]})
                    now = self.disk("characters", "bob")
                    self.assertEqual((now["toggles"]["rage"], now.get("concentration")), (after, None))

    def test_who_cannot_be_paralyzed_goes_on(self):
        self.be("bob", toggles={"rage": "raging"})
        self.give(None, "freedom-of-movement", "bob", token=self.dm)
        self.give(None, "hold-person", "bob", token=self.dm)
        self.assertEqual(self.disk("characters", "bob")["toggles"]["rage"], "raging")
        self.give(None, None, "bob", token=self.dm, own=PARALYZED)
        self.assertEqual(self.disk("characters", "bob")["toggles"]["rage"], "calm", "what the DM made up is no spell")


class OneOddHero(Rules):
    ODD = (None, [], [1, "x"], {}, {"a": 1}, "x", 10 ** 30, -5, 1.5, True, [{"type": None}], [{"type": "speed_times", "value": "x"}])

    def odd_ones(self):
        good = {"id": "e1", "key": "bless", "name": "Bless", "says": "x", "from": {"name": "Ann", "hero": "ann"}, "at": "", "level": 1,
                "amount": 1, "rules": [{"type": "hp_max", "value": 5}], "time": {"rounds": 10}, "left": 5, "day": 1,
                "ends": {"fight": "f-1", "round": 9, "of": "c2", "when": "start", "place": 1}, "hold": {"by": "hero:ann", "id": "b-1"},
                "over": {"why": "time"}, "harm": True, "one": True, "after": "haste-ends", "group": "half-cover", "free": True, "magic": True}
        for k in good:
            yield {n: v for n, v in good.items() if n != k}
            yield from ({**good, k: odd} for odd in self.ODD)
        for part in ("from", "time", "ends", "hold", "over"):
            for k in good[part]:
                yield {**good, part: {n: v for n, v in good[part].items() if n != k}}
                yield from ({**good, part: {**good[part], k: odd}} for odd in self.ODD)

    def test_every_field_missing_and_odd_stops_nobody(self):
        self.fight(1, 1)
        self.bless("bob")
        fight = self.disk("encounters", "current")
        ann, bob = self.disk("characters", "ann"), self.disk("characters", "bob")
        ends = {**fight, "round": 11, "turn": 1}
        cases = [{"effects": [e]} for e in self.odd_ones()] + [{k: odd} for odd in self.ODD for k in (
            "effects", "concentration", "concentrationId", "concentrationLast", "concentrationClock", "concentrationSaves",
            "hp", "toggles", "classes", "choices", "campaignId")]
        cases += [{"concentration": "Bless", "concentrationId": "z", "concentrationClock": {
            "id": "z", "name": "Bless", "time": {"rounds": 10}, k: odd}} for odd in self.ODD for k in ("ends", "time", "left", "level", "over")]
        errors = []
        with mock.patch.object(giving.sys, "stderr") as err:
            err.write = errors.append
            for case in cases:
                odd = {**hero("eve", "Eve"), "effects": [{**self.only("bob", "Bless"), "id": "s"}], **case}
                now, _, _ = giving.settle_all({"eve": odd, "ann": ann, "bob": bob}, ends, fight, ("camp", 3))
                self.assertEqual(now["bob"]["effects"][0]["over"]["why"], "time", case)
        self.assertEqual(errors, [], "each is read as far as it can be, and none is given up")

    def test_the_fight_and_giving_go_on_at_the_table(self):
        self.fight(1, 1)
        odd = [{"id": "e", "name": "x", "ends": {"fight": "f-1"}}, {"id": ["a"], "key": {}}, 7, None]
        for more in ({"effects": odd}, {"concentrationLast": "x", "effects": "y"}):
            with self.subTest(more):
                self.sandbox.write_record("characters", "eve", {**hero("eve", "Eve"), **more})
                self.bless("bob")
                self.fight(2, 1)
                self.give("cid", "aid", "bob")
                self.assertEqual(sorted(self.on("bob")), ["Aid", "Bless"])

    def test_a_giver_whose_file_is_damaged_has_not_let_go(self):
        self.fight(1, 1)
        self.bless("bob")
        (serve.DATA / "characters" / "ann.json").write_text("{", "utf-8")
        self.fight(2, 1)
        self.assertEqual(self.on("bob"), ["Bless"])


class TheTimeOfASpell(Rules):
    """"Concentration, up to 1 minute": it is the spell that has the minute."""

    def test_when_it_is_over_there_is_nothing_left_to_give(self):
        self.fight(1, 1)
        self.bless("bob")
        self.fight(9, 1)
        self.give("ann", "bless", "cid")
        self.assertEqual(self.only("cid", "Bless")["ends"], self.only("bob", "Bless")["ends"])
        self.fight(11, 1)
        ann = self.disk("characters", "ann")
        self.assertEqual((self.on("bob"), self.on("cid"), ann["concentration"], ann["concentrationLast"]["why"]), ([], [], None, "time"))
        self.assertEqual({e["over"]["why"] for h in ("bob", "cid") for e in self.disk("characters", h)["effects"]}, {"time"})
        self.give("ann", "bless", "bob", want=409)
        self.fight(10, 4)
        self.assertEqual((self.on("bob"), self.disk("characters", "ann")["concentration"]), (["Bless"], "Bless"), "a turn taken back")

    def test_also_when_nobody_had_it_yet(self):
        self.fight(1, 1)
        self.holding("ann", "Bless", "b-1")
        self.fight(11, 1)
        self.assertIsNone(self.disk("characters", "ann")["concentration"])

    def test_the_slot_is_the_one_it_was_cast_with(self):
        self.be("ann", classes=[{"class": "cleric", "level": 5}])
        self.change("ann", concentration="Bless", concentrationId="b-1", concentrationLast=None,
                    concentrationClock={"id": "b-1", "name": "Bless", "level": 3})
        self.assertEqual(giving.most_targets(giving.catalogue()["bless"], 3), 5)
        self.give("ann", "bless", "ann", "bob", "cid", token=self.dm)
        self.assertEqual(self.only("bob", "Bless")["level"], 3)
        self.assertEqual(self.disk("characters", "ann")["concentrationClock"]["level"], 3)


    def test_a_page_does_not_say_how_long(self):
        self.fight(1, 1)
        self.change("ann", concentration="Bless", concentrationId="b-1", concentrationLast=None, concentrationClock={
            "id": "b-1", "name": "Bless", "key": "bless", "time": {"minutes": 99999}, "level": 9})
        self.assertEqual(self.disk("characters", "ann")["concentrationClock"]["time"], {"rounds": 10})
        self.give("ann", "bless", "bob", want=400)         # and no slot of level 9 either


class NoStrongerThanTheSheet(Rules):
    def test_what_a_fighter_does_not_have(self):
        self.give("ann", "bardic-inspiration", "bob", amount=12, want=400)
        self.give("ann", "aura-of-protection", "bob", amount=10, want=400)
        self.give("ann", "foresight", "bob", want=400)
        self.give("ann", "aid", "bob", level=9, want=400)
        self.assertEqual(self.on("bob"), [])

    def test_the_aura_is_the_paladins_charisma(self):
        self.assertIn("equal to your Charisma modifier (minimum bonus of +1)", features()["paladin", "Aura of Protection"][1])
        for cha, more, most in ((18, {}, 4), (8, {}, 1), (15, {"choices": {"background:increase": "cha+2,con+1"}}, 3)):
            with self.subTest(cha=cha):
                self.change("bob", effects=[])
                self.be("ann", classes=[{"class": "paladin", "level": 6}], abilities={**hero("a", "A")["abilities"], "cha": cha}, **more)
                self.give("ann", "aura-of-protection", "bob", amount=most + 1, want=400)
                self.give("ann", "aura-of-protection", "bob")
                self.assertEqual(self.only("bob", "Aura of Protection")["amount"], most)
        self.be("ann", classes=[{"class": "paladin", "level": 5}])
        self.give("ann", "aura-of-protection", "bob", want=400)

    def test_the_aura_counts_what_the_paladin_wears(self):
        self.be("ann", classes=[{"class": "paladin", "level": 6}], abilities={**hero("a", "A")["abilities"], "cha": 16})
        stone = {"id": "s", "name": "Ioun Stone (leadership)", "qty": 1}
        for it, most in ((stone, 3), ({**stone, "equipped": True}, 3), ({**stone, "equipped": True, "attuned": True}, 4),
                         ({"id": "m", "name": "My mask", "equipped": True, "effects": [{"type": "ability_set", "ability": "cha", "value": 22}]}, 6)):
            with self.subTest(it=it):
                self.change("bob", effects=[])
                self.be("ann", inventory=[it])
                self.give("ann", "aura-of-protection", "bob", amount=most + 1, want=400)
                self.give("ann", "aura-of-protection", "bob", amount=most)
                self.assertEqual(self.only("bob", "Aura of Protection")["amount"], most)

    def test_what_they_really_have(self):
        for classes, more, key, level in (
                ([{"class": "bard", "level": 1}, {"class": "fighter", "level": 9}], {}, "bardic-inspiration", None),
                ([{"class": "paladin", "level": 5}], {}, "aid", 2),
                ([{"class": "wizard", "level": 5}, {"class": "cleric", "level": 2}], {}, "aid", 4),
                ([{"class": "warlock", "level": 17}], {}, "foresight", 9),
                ([{"class": "warlock", "level": 9}], {}, "freedom-of-movement", 5),
                ([{"class": "hb-seer", "level": 9}], {}, "aid", 5),
                ([{"class": "fighter", "level": 9, "subclass": "hb-knight"}], {}, "aid", 3),
                ([{"class": "fighter", "level": 5}], {"customFeatures": [{"name": "Bardic Inspiration", "level": 1}]}, "bardic-inspiration", None)):
            with self.subTest(classes=classes, key=key):
                self.be("ann", classes=classes, customFeatures=more.get("customFeatures", []))
                self.give("ann", key, "bob", **({"level": level} if level else {}))

    def test_a_homebrew_subclass_with_the_feature(self):
        self.sandbox.write_record("homebrew", "hb-herald", {"id": "hb-herald", "kind": "subclass", "parentClass": "fighter",
                                                            "features": [{"name": "Aura of Courage", "level": 7}]})
        self.be("ann", classes=[{"class": "fighter", "level": 6, "subclass": "hb-herald"}])
        self.give("ann", "aura-of-courage", "bob", want=400)
        self.be("ann", classes=[{"class": "fighter", "level": 7, "subclass": "hb-herald"}])
        self.give("ann", "aura-of-courage", "bob")

    def test_the_dm_is_free(self):
        self.give("ann", "aid", "bob", level=9, token=self.dm)
        self.give(None, "aura-of-protection", "bob", amount=5, token=self.dm)
        self.assertEqual(sorted(self.on("bob")), ["Aid", "Aura of Protection"])

    def test_the_list_says_from_which_level(self):
        have = features()
        for key, spec in giving.catalogue().items():
            if spec.get("feature"):
                with self.subTest(key):
                    self.assertEqual(spec["since"], have[spec["class"], spec["feature"]][0])

    def test_nobody_is_put_to_sleep_by_a_player(self):
        self.assertIn("Unconscious", SPELLS["sequester"])
        self.be("cid", classes=[{"class": "wizard", "level": 13}])
        self.give("cid", "sequester", "ann", want=403)
        for key, spec in giving.catalogue().items():
            said = [r["condition"] for c in [spec, *(spec.get("choices") or [])] for r in c.get("rules") or [] if r["type"] == "condition"]
            if not spec.get("harm") and not spec.get("self"):
                self.assertLessEqual(set(said), {"Invisible", "Deafened"}, key)
        self.fight(1, 1)
        self.holding("cid", "Sleep", "s-1")
        self.give("cid", "sleep", "c1", choice=giving.catalogue()["sleep"]["choices"][-1]["key"])


class OldPagesAndBackups(Rules):
    def test_a_backup_put_back_ends_nothing(self):
        self.bless("bob")
        ann, bob = self.disk("characters", "ann"), self.disk("characters", "bob")
        other = {**hero("cid", "Cid"), "concentration": "Haste", "concentrationId": "c-1"}
        third = {**hero("eve", "Eve"), "concentration": "Fly", "concentrationId": "e-1"}
        for hid in ("ann", "bob", "cid", "eve"):
            (serve.DATA / "characters" / f"{hid}.json").unlink()
        before = self.lines("effect_ended", "effect_back")
        for rec in (bob, other, third, ann):
            self.assertEqual(self.call("PUT", f"/api/characters/{rec['id']}?restore=1", rec, self.dm)[0], 200)
        self.assertEqual(self.disk("characters", "bob")["effects"], bob["effects"])
        self.assertEqual(self.lines("effect_ended", "effect_back"), before)

    def test_a_player_cannot_say_it_is_a_backup(self):
        self.bless("bob")
        self.call("PUT", "/api/characters/ann?restore=1&changed=concentration,concentrationId",
                  {**self.disk("characters", "ann"), "concentration": None, "concentrationId": None}, self.seats["ann"])
        self.assertEqual(self.on("bob"), [])

    def test_a_page_of_3_6_casts_the_next_spell(self):
        self.bless("bob")
        self.change("ann", concentration="Haste", concentrationLast=None)     # and knows no concentrationId
        self.assertEqual(self.on("bob"), [])
        self.assertNotIn("level", self.disk("characters", "ann")["concentrationClock"], "Haste has not the slot of Bless")

    def test_a_page_of_3_6_saves_hit_points_without_aids(self):
        for now, saved, want in ((28, 28, 33), (20, 25, 25), (20, 18, 18), (20, 12, 12)):
            with self.subTest(now=now, saved=saved):
                self.change("bob", hp={"max": 28, "current": now, "temp": 0}, effects=[])
                self.give("ann", "aid", "bob")
                self.change("bob", hp={"max": 28, "current": saved, "temp": 0})
                self.assertEqual(self.disk("characters", "bob")["hp"], {"max": 33, "current": want, "temp": 0})
                self.end({"hero": "bob"}, self.only("bob", "Aid")["id"])
                self.assertEqual(self.disk("characters", "bob")["hp"], {"max": 28, "current": min(28, want), "temp": 0})


class OneOfAKind(Rules):
    def test_the_same_again_keeps_the_stronger_and_the_later(self):
        self.be("ann", classes=[{"class": "cleric", "level": 17}])
        self.give("ann", "aid", "bob", level=9)
        self.give("ann", "aid", "bob", level=2)
        self.assertEqual((self.disk("characters", "bob")["hp"]["max"], self.only("bob", "Aid")["level"]), (68, 9))
        self.assertEqual(len(self.on("bob")), 1)
        self.fight(1, 1)
        self.give("ann", "shield-of-faith", "bob", token=self.dm, time={"rounds": 9})
        self.fight(3, 1)
        self.give("ann", "shield-of-faith", "bob", token=self.dm, time={"rounds": 2})
        self.assertEqual(self.only("bob", "Shield of Faith")["ends"]["round"], 5, "decided for 3.7: the DM's time counts, also when it is less")
        self.give("ann", "shield-of-faith", "bob", token=self.dm, time={"rounds": 10})
        self.assertEqual(self.only("bob", "Shield of Faith")["ends"]["round"], 13)
        self.give("ann", "shield-of-faith", "bob", token=self.dm, time={"minutes": 60})
        self.give("ann", "shield-of-faith", "bob", token=self.dm)
        self.assertEqual(self.only("bob", "Shield of Faith")["time"], {"minutes": 60}, "with no time said, the later end")

    def test_cast_again_it_leaves_the_first(self):
        self.be("ann", classes=[{"class": "wizard", "level": 17}])
        for key in ("magic-weapon", "foresight"):
            with self.subTest(key):
                self.assertIn("The spell ends early if you cast it again", SPELLS[key])
                name = giving.catalogue()[key]["name"]
                self.give("ann", key, "bob")
                self.give("ann", key, "cid")
                self.assertEqual((name in self.on("bob"), name in self.on("cid")), (False, True))
                self.assertIn(("effect_ended", "bob", name), self.lines("effect_ended"))

    def test_the_bond_is_of_two(self):
        self.assertIn("also ends if the spell is cast again on either of the connected creatures", SPELLS["warding-bond"])
        self.give("ann", "warding-bond", "bob")
        self.give("cid", "warding-bond", "eve", token=self.dm)
        self.assertEqual((self.on("bob"), self.on("eve")), (["Warding Bond"], ["Warding Bond"]))
        self.give("bob", "warding-bond", "cid")
        self.assertEqual((self.on("bob"), self.on("cid"), self.on("eve")), (["Warding Bond"], ["Warding Bond"], []))
        self.give("cid", "warding-bond", "ann")
        self.assertEqual((self.on("bob"), self.on("ann")), ([], ["Warding Bond"]))

    def test_one_bardic_die(self):
        self.assertIn("can have only one Bardic Inspiration die at a time", features()["bard", "Bardic Inspiration"][1])
        self.be("ann", classes=[{"class": "bard", "level": 5}])
        self.be("cid", classes=[{"class": "bard", "level": 1}])
        self.give("ann", "bardic-inspiration", "bob")
        self.give("cid", "bardic-inspiration", "bob")
        (one,) = self.disk("characters", "bob")["effects"]
        self.assertEqual(one["amount"], 8, "the stronger of the two")
        self.end({"hero": "bob"}, one["id"], self.seats["bob"], "use")
        self.assertEqual(self.on("bob", every=True), [])


class AfterHaste(Rules):
    """Haste: "When the spell ends, the target is Incapacitated and has a Speed of 0 until the end of its next turn"."""

    def setUp(self):
        super().setUp()
        self.assertIn("until the end of its next turn", SPELLS["haste"])
        self.be("ann", classes=[{"class": "wizard", "level": 5}])
        self.holding("ann", "Haste", "h-1")

    def test_with_no_fight_the_turn_is_over_at_once(self):
        self.give("ann", "haste", "bob")
        self.let_go("ann", "Haste", "h-1")
        self.fight(1, 0)
        self.assertEqual(self.on("bob"), [])

    def test_taken_off_by_hand_it_comes_too(self):
        self.fight(1, 1)
        self.give("ann", "haste", "bob", "c4", token=self.dm)
        self.end({"hero": "bob"}, self.only("bob", "Haste")["id"], self.seats["bob"])
        self.end({"row": "c4"}, self.disk("encounters", "current")["effects"]["c4"][0]["id"])
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.assertEqual([e["name"] for e in self.disk("encounters", "current")["effects"]["c4"]], ["Worn out by Haste"])
        self.fight(1, 3)
        self.assertEqual(self.on("bob"), [])


class Days(Rules):
    def test_a_gift_counts_by_the_day_of_who_gets_it(self):
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "day": 4})
        self.change("bob", self.dm, campaignId="camp")
        self.send("/api/table/close", {}, self.dm)
        self.send("/api/give", {"act": "act-alone-1", "do": "give", "key": "mage-armor", "by": None, "to": [{"hero": "bob"}]})
        self.assertEqual(self.only("bob", "Mage Armor")["day"], 4)
        self.call("PUT", "/api/campaigns/camp?changed=day", {**self.disk("campaigns", "camp"), "day": 9, "_was": {"day": 4}})
        self.assertEqual(self.on("bob"), [])


class WhatPlayersSee(Rules):
    def test_the_caster_finds_their_own_on_a_foe(self):
        self.fight(1, 1)
        self.holding("ann", "Bane", "n-1")
        self.give("ann", "bane", "c1")
        (seen,) = self.call("GET", "/api/encounters/current", token=self.seats["ann"])[1]["effects"]["c1"]
        self.assertEqual(seen["hold"]["id"], "n-1")


class TheSheet(unittest.TestCase):
    """derive() and the screens' helpers, in node."""

    def node(self, body, **given):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        js = """
          const { readFile } = await import('node:fs/promises');
          const at = process.argv[1]; const given = JSON.parse((await import('node:fs')).readFileSync(0, 'utf8'));
          globalThis.fetch = async (u) => ({ ok: true, json: async () => JSON.parse(await readFile(new URL(u), 'utf8')) });
          globalThis.location = { origin: '', hostname: 'localhost' };
          const json = async (p) => JSON.parse(await readFile(new URL(`${at}/app/data/${p}`), 'utf8'));
          const { derive } = await import(`${at}/app/core/derive.js`);
          const g = await import(`${at}/app/core/giving.js`);
          const sources = { srdEffects: await json('srd-effects.json') };
          for (const n of ['classes', 'species', 'backgrounds', 'feats']) sources[n] = await json(`compendium/${n}.json`);
          const list = await g.catalogue();
          const lay = (...keys) => keys.map((k, i) => { const [key, ask] = [k].flat();
            return { ...g.fromList(key, list[key], { level: list[key].level || 0, ...ask }), id: `e${i}`, from: { name: 'Ann' } }; });
          const hero = (cls, level, effects, more) => ({ id: 'x', name: 'X', classes: [{ class: cls, level }], hp: { max: 10, current: 10 }, inventory: [],
            abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 18 }, effects, ...more });
          const sheet = (cls, level, ...keys) => derive(hero(cls, level, lay(...keys)), sources);
          const out = await (async () => {""" + body + """})();
          process.stdout.write(JSON.stringify(out));"""
        done = subprocess.run(["node", "--input-type=module", "-e", js, ROOT.as_uri()], input=json.dumps(given),
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout)

    def test_one_aura_of_protection(self):
        self.assertIn("a creature can benefit from only one Aura of Protection at a time", features()["paladin", "Aura of Protection"][1])
        out = self.node("""return [3, 5].map((amount) => sheet('paladin', 6, ['aura-of-protection', { amount }]).saves.wis.bonus)
          .concat(sheet('paladin', 6).saves.wis.bonus, sheet('fighter', 6, ['aura-of-protection', { amount: 3 }]).saves.wis.bonus);""")
        self.assertEqual(out, [4, 5, 4, 3])

    def test_every_speed_goes_up_and_down(self):
        self.assertIn("any special speed you have increases or decreases by an equal amount for the same duration", GLOSSARY)
        out = self.node("""return ['ray-of-frost', 'longstrider'].map((k) => sheet('fighter', 5, 'fly', k).speeds);""")
        self.assertEqual([(s["walk"], s["fly"]) for s in out], [(20, 50), (40, 70)])

    def test_a_cloud_only_flies(self):
        self.assertIn("only method of movement is a Fly Speed of 10 feet", SPELLS["gaseous-form"])
        out = self.node("""return [['fighter', 1], ['monk', 6], ['barbarian', 5]].map(([c, n]) => sheet(c, n, 'gaseous-form').speeds)
          .concat(sheet('fighter', 1, 'gaseous-form', 'longstrider').speeds);""")
        self.assertEqual([(s["walk"], s["fly"]) for s in out], [(0, 10), (0, 10), (0, 10), (0, 20)])

    def test_freedom_of_movement(self):
        self.assertIn("spells and other magical effects can neither reduce the target's Speed nor cause the target to have the Paralyzed or Restrained",
                      SPELLS["freedom-of-movement"])
        out = self.node("""const own = { id: 'o', key: 'own:x', name: 'Rope', from: { name: 'the DM' }, rules: [{ type: 'condition', condition: 'Restrained' }] };
          const look = (d) => [d.speeds.walk, (d.conditions || []).map((c) => c.name || c)];
          return [['slow'], ['hold-person'], ['web'], ['ray-of-frost']].map((k) => look(sheet('fighter', 1, 'freedom-of-movement', ...k)))
            .concat([look(derive(hero('fighter', 1, [...lay('freedom-of-movement'), own]), sources))]);""")
        self.assertEqual(out, [[30, []]] * 4 + [[0, ["Restrained"]]], "a rope is no magic")

    def test_half_cover_once(self):
        self.assertIn("only from the most protective degree", GLOSSARY)
        out = self.node("""return [['smite-of-protection'], ['smite-of-protection', 'natures-sanctuary']].map((k) => sheet('fighter', 1, ...k))
          .map((d) => [d.ac.total ?? d.ac, d.saves.dex.bonus]);""")
        self.assertEqual(out[0], out[1])

    def test_a_foe_has_immunities_too(self):
        out = self.node("""const { counted } = await import(`${at}/app/core/laid.js`);
          const gob = { ac: 15, conditions: [], immunities: ['poison'] };
          return [counted(gob, lay('silence')).immunities, counted(gob, lay(['calm-emotions', { choice: 'steady' }], 'fear')).conditions];""")
        self.assertEqual(out[0], ["poison", "thunder"])
        self.assertNotIn("Frightened", out[1])

    def test_a_rest_does_not_tell_what_ended_before(self):
        out = self.node("""const [bless, aid] = lay('bless', 'aid');
          const { hero: now, off } = g.without(hero('fighter', 1, [{ ...bless, over: { why: 'concentration' } }, aid]), () => true);
          return [now.effects, off.map((e) => e.name)];""")
        self.assertEqual(out, [[], ["Aid"]])

    def test_a_foe_on_this_screen_lets_go_when_held(self):
        out = self.node("""const fight = { fightId: 'f', started: true, round: 1, turn: 0, effects: {}, combatants: [
            { id: 'c1', concentrating: 'Hold Person', concentrationId: 'g' }, { id: 'c2' }] };
          const [e] = lay('hold-person');
          const effects = g.layOnRows(fight, ['c1', 'c2'], { ...e, id: 'a' }); return g.stopRows({ ...fight, effects }).c1;""")
        self.assertEqual((out["concentrating"], out["concentrationLast"]["held"]), (None, "g"))

    def test_no_odd_effect_stops_a_sheet(self):
        out = self.node("""const bad = []; const odd = [undefined, null, [], [1, 'x'], {}, 'x', 1e30, -5, 1.5, true, [{ type: null }], [{}]];
          const [good] = lay('haste');
          const full = { ...good, amount: 1, over: null, hold: { by: 'c1', id: 'x' }, ends: { fight: 'f', round: 2 }, group: 'g', free: true };
          const tries = Object.keys(full).flatMap((k) => odd.map((v) => ({ ...full, over: undefined, [k]: v })))
            .concat(Object.keys(full.rules[0]).flatMap((k) => odd.map((v) => ({ ...full, over: undefined, rules: [{ ...full.rules[0], [k]: v }] }))));
          for (const e of [...tries, ...odd]) for (const effects of [[e], e]) try {
            const h = hero('fighter', 3, effects); derive(h, sources); g.settleHero(h, { fightId: 'f', started: true, round: 3, turn: 0, combatants: [{ id: 'c1' }] }, () => null);
          } catch (err) { bad.push([e, String(err)]); }
          return bad.slice(0, 5);""")
        self.assertEqual(out, [])


if __name__ == "__main__":
    unittest.main()
