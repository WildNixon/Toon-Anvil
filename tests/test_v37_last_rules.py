"""How long a held spell lasts, for everybody the same, and what a turn taken back gives back."""
from __future__ import annotations

import unittest

from tests._harness import serve
from tests import test_v37_fix_rules as rules
from tests.test_v37_given import fighter
import giving

WIZARD = [{"class": "wizard", "level": 9}]


class Last(rules.Rules):
    def ends(self, hid, name):
        return self.only(hid, name)["ends"]["round"]

    def holds(self, hid):
        return self.disk("characters", hid)["concentration"]

    def dm_gives(self, by, key, *to, **more):
        return self.give(by, key, *to, token=self.dm, **more)

    def note(self, hid, kind):
        """What the buttons of modes/combat/focus.js save."""
        now = self.disk("characters", hid)
        last, clock = now["concentrationLast"], now.get("concentrationClock") or {}
        if kind == "OK":
            return self.change(hid, concentrationLast=None)
        more = {"concentrationClock": {"id": last["held"], "name": last["on"], **({"level": clock["level"]} if "level" in clock else {}),
                                       "longer": {k: clock[k] for k in ("time", "ends", "left", "day") if k in clock}}} if last["why"] == "time" else {}
        return self.change(hid, concentration=last["on"], concentrationId=last["held"], concentrationLast=None, **more)


class TheDmSaysHowLong(Last):
    def test_more_rounds(self):
        self.fight(1, 1)
        self.holding("ann", "Bless", "b-1")
        self.dm_gives("ann", "bless", "bob", time={"rounds": 20})
        self.fight(12, 1)
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Bless"], "Bless"))
        self.give("ann", "bless", "cid")
        self.assertEqual(self.ends("cid", "Bless"), 21, "whoever gets it later has it as long")
        self.fight(21, 1)
        self.assertEqual((self.on("bob"), self.on("cid"), self.holds("ann")), ([], [], None))

    def test_minutes_until_a_rest_and_for_good(self):
        for i, time in enumerate(({"minutes": 60}, {"rest": "short"}, {})):
            with self.subTest(time):
                self.fight(1, 1, fightId=f"f-{i}")
                self.holding("ann", "Bless", f"b-{i}")
                self.dm_gives("ann", "bless", "bob", time=time)
                self.fight(51, 1)
                self.assertEqual((self.on("bob"), self.holds("ann")), (["Bless"], "Bless"))

    def test_late_in_the_spell(self):
        for i, time in enumerate(({"minutes": 1}, {"turn": "end", "of": "bearer"}, {"rounds": 1})):
            with self.subTest(time):
                self.fight(1, 1, fightId=f"f-{i}")
                self.holding("ann", "Bless", f"b-{i}")
                self.give("ann", "bless", "cid")
                self.fight(10, 3)
                self.dm_gives("ann", "bless", "bob", time=time)
                self.fight(11, 1)
                self.assertEqual((self.on("bob"), self.holds("ann"), self.on("cid")), (["Bless"], "Bless", []))
                self.fight(11, 3)
                there = "minutes" in time
                self.assertEqual((bool(self.on("bob")), bool(self.holds("ann"))), (there, there))

    def test_less_is_for_that_one(self):
        self.fight(1, 1)
        self.holding("ann", "Bless", "b-1")
        self.dm_gives("ann", "bless", "bob", time={"rounds": 2})
        self.give("ann", "bless", "cid")
        self.fight(3, 1)
        self.assertEqual((self.on("bob"), self.on("cid"), self.holds("ann")), ([], ["Bless"], "Bless"))


class Extended(Last):
    def test_the_text(self):
        self.assertIn("double", str(rules.features()["sorcerer", "Extended Spell"]).lower())

    def test_the_caster_says_so_when_its_time_is_over(self):
        self.be("ann", classes=WIZARD)
        self.fight(1, 1)
        self.holding("ann", "Haste", "h-1")
        self.give("ann", "haste", "bob")
        self.dm_gives("ann", "haste", "cid", time={"rounds": 3})
        for r in (4, 6, 11):
            self.fight(r, 1)
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Worn out by Haste"], None))
        self.note("ann", "extended")
        self.assertEqual((self.on("bob"), self.on("cid"), self.holds("ann")), (["Haste"], [], "Haste"), "not who had it for less")
        self.fight(20, 1)
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], "Haste"))
        self.fight(21, 1)
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Worn out by Haste"], None))

    def test_a_page_cannot_say_which_time_it_was(self):
        now = {"concentrationClock": {"id": "h", "name": "Haste", "longer": {"time": {"rounds": 3}}, "time": {"minutes": 9}}}
        for was in ({"id": "h", "time": {"rounds": 10}, "over": {"why": "time"}}, {"id": "h", "time": {"rounds": 3}},
                    {"id": "g", "time": {"rounds": 3}, "over": {"why": "time"}}, None):
            hero = dict(now)
            giving.clock_from_page(hero, {"concentrationClock": was})
            self.assertEqual(hero["concentrationClock"], {"id": "h", "name": "Haste"}, was)


class NotInThisFight(Last):
    def test_the_fight_of_others_is_not_their_clock(self):
        self.change("eve", self.dm, campaignId="other", concentration="Bless", concentrationId="b-1")
        self.fight(1, 1)
        self.fight(11, 1)
        self.assertEqual(self.holds("eve"), "Bless")

    def test_but_it_is_when_somebody_in_it_has_the_spell(self):
        for to in ("bob", "c4"):
            with self.subTest(to):
                self.fight(1, 1, fightId=f"f-{to}")
                self.change("eve", self.dm, concentration="Bless", concentrationId=f"b-{to}", concentrationLast=None)
                self.dm_gives("eve", "bless", to)
                self.fight(11, 1)
                self.assertIsNone(self.holds("eve"))

    def test_given_before_that_fight(self):
        self.change("eve", self.dm, concentration="Bless", concentrationId="b-1", concentrationLast=None)
        self.dm_gives("eve", "bless", "bob")
        self.fight(1, 1)
        self.fight(11, 1)
        self.assertEqual((self.on("bob"), self.holds("eve")), ([], None))


class AloneAtThisComputer(Last):
    def setUp(self):
        super().setUp()
        self.send("/api/table/close", {}, self.dm)
        self.change("eve", self.dm, classes=WIZARD, concentration="Haste", concentrationId="h-1")
        self.dm_gives("eve", "haste", "bob")

    def clock(self, fight, was=None):
        self.send("/api/give", {"do": "clock", "fight": fight, "was": was})

    def solo(self, *who, round_=1, turn=0, name="solo-1"):
        return {"fightId": name, "started": True, "round": round_, "turn": turn, "combatants": [fighter(i, h) for i, h in enumerate(who, 2)]}

    def lets_go(self):
        self.change("eve", self.dm, concentration=None, concentrationId=None, concentrationLast={**rules.LAST, "on": "Haste", "held": "h-1"})

    def test_who_is_not_in_that_fight_is_not_worn_out(self):
        self.clock(self.solo("ann"))
        self.lets_go()
        self.assertEqual(self.on("bob"), [])

    def test_who_is_in_it_is_until_the_end_of_their_turn(self):
        self.clock(self.solo("ann", "bob"))
        self.lets_go()
        self.assertEqual((self.on("bob"), self.only("bob", "Worn out by Haste")["ends"]["round"]), (["Worn out by Haste"], 1))
        self.clock(self.solo("ann", "bob", round_=2), self.solo("ann", "bob"))
        self.assertEqual(self.on("bob"), [])

    def test_a_screen_that_was_closed_costs_no_turn_of_the_next_fight(self):
        self.clock(self.solo("ann", "bob"))
        self.lets_go()
        self.clock(self.solo("bob", name="solo-2"))
        self.assertEqual(self.on("bob"), [])

    def test_a_fight_without_them_does_not_time_their_spell(self):
        self.clock(self.solo("ann"))
        self.clock(self.solo("ann", round_=11), self.solo("ann"))
        self.assertEqual((self.on("bob"), self.holds("eve")), (["Haste"], "Haste"))


class ATurnTakenBack(Last):
    """Ann's Haste is on Bob, who holds Bless on Cid."""

    def hasted(self, bless_at=1):
        self.be("ann", classes=WIZARD)
        self.fight(1, 1)
        self.holding("ann", "Haste", "h-1")
        self.give("ann", "haste", "bob")
        self.fight(bless_at, 1)
        self.holding("bob", "Bless", "b-9")
        self.give("bob", "bless", "cid")

    def test_what_worn_out_broke_comes_back_with_haste(self, bless_at=5):
        self.hasted(bless_at)
        self.fight(11, 1)
        self.assertEqual((self.on("bob"), self.holds("bob"), self.on("cid")), (["Worn out by Haste"], None, []))
        told = len(self.broken())
        self.fight(11, 0)
        self.assertEqual((self.on("bob"), self.holds("bob"), self.on("cid")), (["Haste"], "Bless", ["Bless"]))
        self.assertEqual(len(self.broken()), told, "and nobody is told that it broke once more")

    def test_also_when_his_own_minute_was_over_in_the_same_turn(self):
        self.test_what_worn_out_broke_comes_back_with_haste(bless_at=1)

    def broken(self):
        return [x for x in serve.EVENT_LOG.read_text("utf-8").splitlines() if "concentration_broken" in x]

    def test_also_for_a_foe(self):
        self.be("ann", classes=WIZARD)
        self.fight(1, 1)
        self.holding("ann", "Haste", "h-1")
        self.dm_gives("ann", "haste", "c4")
        self.foe_holds("c4", "Hold Person", "g-1")
        self.dm_gives("c4", "hold-person", "bob")
        self.fight(11, 1, combatants=self.disk("encounters", "current")["combatants"])
        self.assertEqual((self.row("c4")["concentrating"], self.on("bob")), (None, []))
        self.fight(11, 0, combatants=self.disk("encounters", "current")["combatants"])
        self.assertEqual((self.row("c4")["concentrating"], self.on("bob")), ("Hold Person", ["Hold Person"]))

    def test_what_they_cast_since_stays(self):
        self.hasted(5)
        self.fight(11, 1)
        self.fight(11, 3)
        self.holding("bob", "Bane", "n-1")
        self.fight(11, 0)
        self.assertEqual(self.holds("bob"), "Bane")

    def test_after_the_note_was_read(self):
        self.fight(1, 1)
        self.bless("bob")
        self.fight(11, 1)
        self.note("ann", "OK")
        self.fight(11, 2)
        self.fight(11, 0)
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Bless"], "Bless"))

    def test_but_not_what_was_lost_before_its_time(self):
        self.fight(1, 1)
        self.bless("bob")
        self.let_go("ann", "Bless", "b-1")
        self.fight(11, 1)
        self.note("ann", "OK")
        self.fight(11, 0)
        self.assertEqual((self.on("bob"), self.holds("ann")), ([], None))


class OddTimes(Last):
    def test_an_odd_effect_stops_no_gift(self):
        self.fight(1, 1)
        for part in ({"rest": ["a"]}, {"turn": {}}, {"of": ["x"]}, {"turn": "end", "of": {}}):
            with self.subTest(part):
                self.change("bob", self.dm, effects=[{"id": "q", "key": "aid", "name": "Aid", "from": {"name": "Cid", "hero": "cid"},
                                                      "time": part, "rules": []}])
                self.give("cid", "aid", "bob")
                self.assertEqual(self.on("bob"), ["Aid"])

    def test_nor_does_any_odd_field(self):
        fight = {"fightId": "f-1", "started": True, "round": 2, "turn": 0, "combatants": [fighter(1), fighter(3, "bob")]}
        new = {"id": "n", "key": "bless", "name": "Bless", "from": {"name": "Ann", "hero": "ann"}, "level": 1, "amount": 1, "day": 1,
               "hold": {"by": "hero:ann", "id": "b-1"}, "time": {"minutes": 1}, "rules": []}
        for odd in rules.OneOddHero.odd_ones(rules.OneOddHero):
            for e in (odd, {k: v for k, v in odd.items() if k != "over"}):
                giving.lay_on_hero({"id": "bob", "effects": [e]}, new, fight)


class WithoutAServer(unittest.TestCase):
    """core/giving.js in node."""
    node = rules.TheSheet.node

    SETUP = """
      const fight = (round, turn = 0, ids = ['ann', 'bob', 'cid']) => ({ fightId: 'f', started: true, round, turn,
        combatants: ids.map((id, i) => ({ id: `c${i}`, characterId: id })) });
      const all = {};
      const put = (id, more) => { all[id] = { id, name: id, hp: { max: 10, current: 10 }, effects: [], ...more }; };
      let was = null;
      const settle = (f) => {                         // as settleLocal() in hand.js
        for (const stop of [false, true]) for (const id of Object.keys(all)) {
          all[id] = g.settleHero(all[id], f, (x) => all[x], was, null, true, stop).hero || all[id];
        }
        was = f;
      };
      const give = async (key, by, to, f, time) => {
        const { entry } = await g.entryFor({ key, act: `${key}-${to}`, level: list[key].level, ...(time ? { time } : {}) }, all[by]);
        if (time) all[by] = g.lasting(all[by], entry, f, [`hero:${to}`]);
        all[to] = g.layOnHero(all[to], entry, f);
      };
      const on = (id) => all[id].effects.filter((e) => !e.over).map((e) => e.name);
      const holding = (spell, id) => ({ concentration: spell, concentrationId: id });
    """

    def test_the_dms_time(self):
        out = self.node(self.SETUP + """const got = [];
          for (const time of [{ rounds: 20 }, { minutes: 60 }, {}]) {
            put('ann', holding('Bless', 'b')); put('bob'); was = null; settle(fight(1));
            await give('bless', 'ann', 'bob', fight(1), time); settle(fight(12)); got.push([on('bob'), all.ann.concentration]);
          } return got;""")
        self.assertEqual(out, [[["Bless"], "Bless"]] * 3)

    def test_the_fight_of_others(self):
        out = self.node(self.SETUP + """const got = [];
          for (const ids of [['cid'], ['bob', 'cid']]) { put('ann', holding('Bless', 'b')); put('bob'); put('cid'); was = null;
            await give('bless', 'ann', 'bob', null); settle(fight(1, 0, ids)); settle(fight(11, 0, ids)); got.push(all.ann.concentration); }
          return got;""")
        self.assertEqual(out, ["Bless", None])

    def test_a_turn_taken_back(self):
        out = self.node(self.SETUP + """const got = [];
          for (const order of [['ann', 'bob', 'cid'], ['bob', 'cid', 'ann']]) {
            for (const id of order) { delete all[id]; put(id, id === 'ann' ? holding('Haste', 'h') : id === 'bob' ? holding('Bless', 'b') : {}); }
            was = null; settle(fight(1)); await give('haste', 'ann', 'bob', fight(1)); await give('bless', 'bob', 'cid', fight(1));
            settle(fight(11)); got.push([on('bob'), all.bob.concentration, on('cid')]);
            all.ann = { ...all.ann, concentrationLast: null }; settle(fight(11, 1)); settle(fight(10)); got.push([on('bob'), all.bob.concentration, on('cid')]);
          } return got;""")
        self.assertEqual(out, [[["Worn out by Haste"], None, []], [["Haste"], "Bless", ["Bless"]]] * 2)

    def test_extended(self):
        out = self.node(self.SETUP + """globalThis.document = { addEventListener() {}, documentElement: {} };
          const { takeBack } = await import(`${at}/app/modes/combat/focus.js`);
          put('ann', holding('Haste', 'h')); put('bob'); settle(fight(1)); await give('haste', 'ann', 'bob', fight(1));
          const got = []; settle(fight(11)); all.ann = takeBack(all.ann, all.ann.concentrationLast.id).hero;
          for (const r of [11, 20, 21]) { settle(fight(r)); got.push([on('bob'), all.ann.concentration]); } return got;""")
        self.assertEqual(out, [[["Haste"], "Haste"], [["Haste"], "Haste"], [["Worn out by Haste"], None]])


if __name__ == "__main__":
    unittest.main()
