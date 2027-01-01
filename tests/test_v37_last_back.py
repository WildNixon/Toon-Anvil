"""A casting that is called off or never arrives leaves the world as it was; until then the old spell only waits to end."""
from __future__ import annotations

import json
import unittest

import tests.test_v37_effects as effects
import tests.test_v37_fix_screens as screens
from tests import doors
from tests import test_v37_fix_rules as rules
from tests._harness import serve
from tests.test_v37_given import Table
from tests.test_v37_last_rules import WithoutAServer
import giving

setUpModule, tearDownModule = screens.setUpModule, screens.tearDownModule

HELD = ("concentration", "concentrationId", "concentrationSaves", "concentrationLast", "concentrationClock")
WIZARD = {"classes": [{"class": "wizard", "level": 10}], "hasMaterials": ["focus"]}


class Doors(Table):
    """What the pages save, over HTTP."""

    def cast(self, hid, spell, ident, act=None, token=None, level=1):
        """castIt() in sheet.js: with `act` it is owed until somebody has it."""
        now = self.disk("characters", hid)
        owed = [*(now.get("toGive") or []), {"act": act, "name": spell, "level": level, "took": {"slot": level},
                                             "was": {k: now.get(k) for k in HELD}, "held": ident}] if act else now.get("toGive")
        self.change(hid, token, concentration=spell, concentrationId=ident, concentrationSaves=None, concentrationLast=None,
                    concentrationClock={"id": ident, "name": spell, "level": level}, toGive=owed)

    def back(self, hid, act, token=None):
        """giveBack() in owed.js."""
        now = self.disk("characters", hid)
        one = next(x for x in now["toGive"] if x["act"] == act)
        self.change(hid, token, **(one.get("was") or dict.fromkeys(HELD)), toGive=[x for x in now["toGive"] if x is not one] or None)

    def nobody(self, hid, act):
        self.change(hid, toGive=[x for x in self.disk("characters", hid)["toGive"] if x["act"] != act] or None)

    def haste(self, fight=True):
        self.change("ann", self.dm, **WIZARD)
        if fight:
            self.fight(1, 1)
        self.cast("ann", "Haste", "h-1", level=3)
        self.give("ann", "haste", "bob")
        self.assertEqual(self.on("bob"), ["Haste"])

    def ended(self):
        types = ("effect_ended", "effect_back", "concentration_broken")
        path = serve.EVENT_LOG
        rows = [json.loads(x) for x in path.read_text("utf-8").splitlines()] if path.exists() else []
        return [(e["type"], e["characterId"], e["payload"].get("name") or e["payload"].get("spell")) for e in rows if e["type"] in types]


class CalledOff(Doors):
    def test_what_others_had_stays_and_nothing_is_said(self):
        for token in (None, self.dm):
            with self.subTest(dm=bool(token)):
                self.haste()
                had, clock = self.disk("characters", "bob")["effects"], self.disk("characters", "ann")["concentrationClock"]
                self.cast("ann", "Hold Person", "p-1", "owed-0001", token)
                self.assertEqual(self.disk("characters", "bob")["effects"], had, "it only waits to end")
                self.back("ann", "owed-0001", token)
                ann = self.disk("characters", "ann")
                self.assertEqual((ann["concentrationId"], ann["concentrationClock"], ann["toGive"]), ("h-1", clock, None))
                self.assertEqual((self.disk("characters", "bob")["effects"], self.ended()), (had, []))

    def test_on_a_foe_too(self):
        self.fight(1, 1)
        self.cast("ann", "Bless", "b-1")
        self.give("ann", "bless", "c4")
        lain = self.disk("encounters", "current")["effects"]
        self.cast("ann", "Bane", "b-2", "owed-0001")
        self.assertEqual(self.disk("encounters", "current")["effects"], lain)
        self.back("ann", "owed-0001")
        self.assertEqual(self.disk("encounters", "current")["effects"], lain)

    def test_two_in_a_row_and_a_new_one_of_the_same(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001")
        self.cast("ann", "Haste", "h-2", "owed-0002", level=3)
        self.assertEqual(self.on("bob"), ["Haste"])
        self.back("ann", "owed-0002")
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.disk("characters", "ann")["concentrationId"], self.ended()), (["Haste"], "h-1", []))


class ItEndsForGood(Doors):
    def test_when_somebody_has_the_new_one(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001", level=2)
        self.give("ann", "hold-person", "c4", act="owed-0001")
        self.assertIsNone(self.disk("characters", "ann")["toGive"], "the same act closes it, whatever becomes of the page")
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.assertEqual(sorted(self.ended()), [("concentration_broken", "ann", "Haste"), ("effect_ended", "bob", "Haste")])

    def test_when_it_is_for_nobody(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001")
        self.nobody("ann", "owed-0001")
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])

    def test_when_the_turn_has_passed_and_the_page_is_gone(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001")
        self.fight(1, 1, note="nothing moved")
        self.assertEqual(self.on("bob"), ["Haste"])
        self.fight(1, 2)
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.assertEqual(sorted(self.ended()), [("concentration_broken", "ann", "Haste"), ("effect_ended", "bob", "Haste")])
        self.back("ann", "owed-0001")
        ann = self.disk("characters", "ann")
        self.assertEqual((ann["concentration"], ann["concentrationId"], self.on("bob")), (None, None, ["Worn out by Haste"]))

    def test_without_a_fight_at_the_first_turn_of_the_next_or_a_new_day(self):
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "day": 1})
        for how in ("fight", "day"):
            with self.subTest(how):
                self.change("ann", self.dm, campaignId="camp")
                self.change("bob", self.dm, campaignId="camp")
                self.haste(fight=False)
                self.cast("ann", "Hold Person", "p-1", "owed-0001")
                self.assertEqual(self.on("bob"), ["Haste"])
                if how == "fight":
                    self.fight(1, 1)
                    self.assertEqual(self.on("bob"), ["Haste"])
                    self.fight(1, 2)
                    self.assertEqual(self.on("bob"), ["Worn out by Haste"])
                    self.nobody("ann", "owed-0001")
                    self.call("DELETE", "/api/encounters/current", token=self.dm)
                else:
                    camp = self.disk("campaigns", "camp")
                    self.assertEqual(self.call("PUT", "/api/campaigns/camp", {**camp, "day": 2}, self.dm)[0], 200)
                    self.assertEqual(self.on("bob"), [])

    def test_when_she_loses_the_new_one(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001")
        self.change("ann", concentration=None, concentrationId=None, concentrationLast={**rules.LAST, "on": "Hold Person", "held": "p-1"})
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])


class HerOwnSave(Doors):
    """A player's page says what was cast, and not since when."""

    def test_given_back_it_ends_when_it_would_have(self):
        self.fight(1, 1)
        self.cast("ann", "Bless", "b-1")
        for n, token in enumerate((None, self.dm)):
            self.fight(5 + n, 1)
            self.cast("ann", "Hold Person", f"p-{n}", f"owed-000{n}", token)
            self.back("ann", f"owed-000{n}", token)
            self.assertEqual(self.disk("characters", "ann")["concentrationClock"]["ends"]["round"], 11)
        self.fight(11, 1)
        self.assertIsNone(self.disk("characters", "ann")["concentration"])

    def test_a_clock_taken_off_or_changed_stays(self):
        self.fight(1, 1)
        self.cast("ann", "Bless", "b-1")
        clock = self.disk("characters", "ann")["concentrationClock"]
        self.fight(9, 1)
        for new in (None, {"id": "b-1", "name": "Bless", "level": 4}, {**clock, "time": {"rounds": 99}, "ends": None}):
            with self.subTest(new):
                self.change("ann", concentrationClock=new)
                self.assertEqual(self.disk("characters", "ann")["concentrationClock"], clock)

    def test_a_page_cannot_make_an_old_spell_wait(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001")
        self.fight(1, 2)
        owed = self.disk("characters", "ann")["toGive"]
        was = {"concentration": "Haste", "concentrationId": "h-1"}
        self.change("ann", toGive=[{**owed[0], "was": was}, {"act": "owed-0002", "name": "X", "held": "p-1", "was": was}])
        self.assertEqual([x.get("was") for x in self.disk("characters", "ann")["toGive"]], [None, None])

    def test_nor_say_how_long_the_old_one_had(self):
        self.fight(1, 1)
        self.cast("ann", "Bless", "b-1")
        now = self.disk("characters", "ann")
        was = {k: now.get(k) for k in HELD}
        self.change("ann", concentration="Bane", concentrationId="b-2", concentrationClock=None, toGive=[
            {"act": "owed-0001", "name": "Bane", "held": "b-2", "since": {"round": 1}, "was": {**was, "concentrationClock": {**was["concentrationClock"], "time": {"minutes": 999}}}}])
        one = self.disk("characters", "ann")["toGive"][0]
        self.assertEqual((one["was"]["concentrationClock"], one["since"]), (was["concentrationClock"], {"fight": "f-1", "round": 1, "of": "c2"}))


class Curse(Doors):
    def test_its_level_is_kept_for_who_gets_it_later(self):
        self.change("ann", self.dm, **WIZARD)
        for level, minutes, held in ((4, 10, True), (5, 480, False)):
            with self.subTest(level):
                self.cast("ann", "Bestow Curse", f"c-{level}", level=level)
                self.assertEqual(self.disk("characters", "ann")["concentrationClock"]["level"], level)
                self.change("ann", notes="another save")
                self.fight(level, 1)
                self.give("ann", "bestow-curse", "c4", choice="str")
                one = self.disk("encounters", "current")["effects"]["c4"][0]
                self.assertEqual((one["level"], one["time"], "hold" in one), (level, {"minutes": minutes}, held))


class NoServer(unittest.TestCase):
    """The same in core/giving.js, and both say the same."""
    node, SETUP = rules.TheSheet.node, WithoutAServer.SETUP

    def test_it_waits_and_then_ends(self):
        out = self.node(self.SETUP + """
          const { giveBack, given: closed, heldNow } = await import(`${at}/app/core/owed.js`);
          const got = [];
          for (const how of ['off', 'nobody', 'turn', 'lost']) for (const order of [['ann', 'bob'], ['bob', 'ann']]) {
            for (const id of Object.keys(all)) delete all[id];
            for (const id of order) put(id, id === 'ann' ? holding('Haste', 'h') : {});
            was = null; settle(fight(1)); await give('haste', 'ann', 'bob', fight(1));
            const before = JSON.stringify([all.ann, all.bob]);
            all.ann = { ...all.ann, ...holding('Hold Person', 'p'), concentrationClock: { id: 'p', name: 'Hold Person', level: 2 },
              toGive: [{ act: 'x', name: 'Hold Person', held: 'p', was: heldNow(all.ann) }] };
            settle(fight(1)); const between = on('bob');
            if (how === 'off') all.ann = giveBack(all.ann, 'x').hero;
            if (how === 'nobody') all.ann = closed(all.ann, 'x');
            if (how === 'lost') all.ann = { ...all.ann, ...holding(null, null) };
            settle(fight(1, how === 'turn' ? 1 : 0));
            got.push([how, between, on('bob'), all.ann.concentration]);
            if (how === 'off') { const { concentrationSaves, concentrationLast, toGive, ...ann } = all.ann; got.push(JSON.stringify([ann, all.bob]) === before); }
          } return got;""")
        self.assertEqual(out, [["off", ["Haste"], ["Haste"], "Haste"], True] * 2 + [["nobody", ["Haste"], ["Worn out by Haste"], "Hold Person"]] * 2
                         + [["turn", ["Haste"], ["Worn out by Haste"], "Hold Person"]] * 2 + [["lost", ["Haste"], ["Worn out by Haste"], None]] * 2)

    def test_both_say_the_same(self):
        rows = [{"id": "c0", "characterId": "ann"}, {"id": "c1", "characterId": "bob"}, {"id": "c2", "characterId": "cid"}]
        fight = {"fightId": "f", "started": True, "round": 2, "turn": 1, "combatants": rows}
        now = {"fight": "f", "round": 2, "of": "c1"}
        was = {"concentration": "Bless", "concentrationId": "b", "concentrationClock": None}
        ann = {"id": "ann", "name": "Ann", "concentration": "Bane", "concentrationId": "n"}
        one = {"act": "a", "name": "Bane", "held": "n", "was": was}
        cases = [[{**ann, "toGive": owed, **more}, f, day, timed]
                 for owed in ([one], [{**one, "since": now}], [{**one, "since": {**now, "round": 1}}], [{**one, "held": "z"}], "odd", [None, one], [{**one, "was": {"concentration": None}}],
                              [{**one, "was": {"concentration": "Bless"}}, {"act": "b", "name": "Aid"}], [{**one, "held": "m"}, {**one, "act": "c", "was": {**was, "concentrationId": "m"}}])
                 for more in ({}, {"concentration": None}, {"concentration": "Bestow Curse", "concentrationClock": {"id": "n", "name": "Bestow Curse", "level": 5}})
                 for f in (fight, {**fight, "combatants": rows[1:]}, None) for day in (None, 3) for timed in (True, False)]
        def answers(case):
            hero, lines = giving.settle_hero(case[0], case[1], {"ann": case[0]}.get, None, case[2], case[3])
            return [giving.waiting(case[0]), hero, lines]
        got = self.node("""const { waiting } = await import(`${at}/app/core/owed.js`);
          return given.cases.map(([h, f, day, timed]) => { const s = g.settleHero(h, f, (id) => (id === 'ann' ? h : undefined), null, day, timed);
            return [waiting(h), s.hero, s.lines]; });""", cases=cases)
        self.assertEqual(got, [answers(c) for c in cases])


class AtATable(doors.Doors, screens.Table):
    def test_haste_stays_on_bob_when_hold_person_is_called_off(self):
        self.table()
        a = self.disk("characters", "ann")
        spells = ["haste", "hold-person"]
        self.keep("characters", {**a, "classes": [{"class": "wizard", "level": 5}], "hasMaterials": ["focus"], "spells": {"known": spells, "prepared": spells}})
        ann = self.phone("ann", self.ann)
        self.cast(ann, "Haste")
        self.pick(ann, "Bob")
        self.came(lambda: self.has("bob"), ["Haste"])
        for off in (True, False):
            ann.wait_for_selector(".action-sheet", state="detached")
            ann.wait_for_timeout(700)
            self.cast(ann, "Hold Person", level=2)
            self.anyway(ann)
            ann.wait_for_selector(".give-who")
            self.assertEqual(self.has("bob"), ["Haste"], "it only waits to end")
            if off:
                ann.keyboard.press("Escape")
                self.told(ann, "What Hold Person cost is back.")
                now = self.disk("characters", "ann")
                self.assertEqual((self.has("bob"), now["concentration"], self.spent()), (["Haste"], "Haste", {"3": 1}))
                self.assertEqual(self.story("concentration_broken") + self.story("concentration_back") + self.story("effect_ended"), [])
                self.overview(ann)
                self.shows(ann, "Your Haste is on Bob.", effects.PANEL)
            else:
                ann.click(".action-sheet button:text-is('Nobody: it missed, or they saved')")
                self.came(lambda: self.has("bob"), ["Worn out by Haste"])
                self.came(lambda: [e["payload"]["spell"] for e in self.story("concentration_broken")], ["Haste"])

    def test_a_curse_of_level_5_is_given_later_and_ends_no_other_spell(self):
        a = self.disk("characters", "ann")
        self.keep("characters", {**a, **WIZARD, "concentration": "Bless", "concentrationId": "b-1", "spells": {"known": ["bestow-curse"], "prepared": ["bestow-curse"]}})
        self.table()
        fight = self.disk("encounters", "current")
        self.keep("encounters", {**fight, "started": False, "combatants": []})
        ann = self.phone("ann", self.ann)
        self.cast(ann, "Bestow Curse", level=5)
        self.came(self.spent, {"5": 1})
        self.assertEqual(self.disk("characters", "ann")["concentrationId"], "b-1")
        self.overview(ann)
        self.shows(ann, "Bestow Curse is paid for, and nobody has it yet.", effects.PANEL)
        self.request("PUT", "/api/encounters/current", fight, token=self.dm)
        self.press(ann, "Give it", effects.PANEL + " .given-mine:has-text('Bestow Curse')")
        self.pick(ann, "Goblin 5")
        self.came(lambda: [(e["level"], e["time"], "hold" in e) for e in self.disk("encounters", "current").get("effects", {}).get("c5", [])],
                  [(5, {"minutes": 480}, False)])


class OnThisDevice(effects.Effects):
    def test_what_waits_is_settled_when_it_is_answered(self):
        """changeRecord() with no server: hand.js settles by itself."""
        page = self.page(role="player")
        page.goto(f"{self.base}/?storage=memory#combat")
        page.wait_for_selector("main button:text-is('New encounter')")
        ann = {**self.disk("characters", "ann"), "concentration": "Bless", "concentrationId": "b-1"}
        out = page.evaluate("""async (heroes) => {
          const { db, changeRecord } = await import('/core/db.js');
          const { startConcentration } = await import('/core/engine.js');
          const o = await import('/core/owed.js');
          for (const h of heroes) await db.put('characters', h);
          (await import('/core/store.js')).setState({ characters: await db.list('characters') });
          await (await import('/core/hand.js')).hand({ do: 'give', key: 'bless', by: 'ann', level: 1, to: [{ hero: 'bob' }] });
          const got = [];
          const change = async (fn) => { await changeRecord('characters', await db.get('characters', 'ann'), fn);
            await new Promise((r) => { setTimeout(r, 400); });
            got.push((await db.get('characters', 'bob')).effects.map((e) => e.over?.why || 'counts')); };
          const cast = (c) => { const n = startConcentration(c, 'Bane', 'cast', 1).hero;
            return o.owe(n, { act: 'x', name: 'Bane', was: o.heldNow(c), held: n.concentrationId }); };
          await change(cast); await change((c) => o.giveBack(c, 'x').hero); await change(cast); await change((c) => o.given(c, 'x'));
          return got;
        }""", [ann, self.disk("characters", "bob")])
        self.assertEqual(out[:3], [["counts"]] * 3)
        self.assertIn(out[3], ([], ["concentration"]))


del Table, WithoutAServer

if __name__ == "__main__":
    unittest.main()
