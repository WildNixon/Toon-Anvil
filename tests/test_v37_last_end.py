"""The last repairs of 3.7: the DM's time over a rest and when it is less, "It was extended" for
everybody, castings owed in any order, slips put right, and the debt that ends with the gift."""
from __future__ import annotations

import time
import unittest
from unittest import mock

import tests.test_v37_effects as effects
import tests.test_v37_fix_screens as screens
from tests import doors
from tests import test_v37_fix_rules as rules
from tests import test_v37_last_back as back
from tests import test_v37_last_rules as last
from tests._harness import serve
from tests.test_v37_effects import PANEL
from tests.test_v37_given import fighter

setUpModule, tearDownModule = screens.setUpModule, screens.tearDownModule

RAGING = {"classes": [{"class": "barbarian", "level": 5}], "toggles": {"rage": "raging"}}


class Doors(back.Doors):
    node = rules.TheSheet.node

    def back(self, hid, act, token=None):
        """The real giveBack() of owed.js, saved as a page saves it."""
        now = self.disk("characters", hid)
        out = self.node("""const { giveBack } = await import(`${at}/app/core/owed.js`);
          return giveBack(given.hero, given.act).hero;""", hero=now, act=act)
        self.change(hid, token, **{k: v for k, v in out.items() if v != now.get(k)})

    def let_go(self, hid):
        now = self.disk("characters", hid)
        self.change(hid, concentration=None, concentrationId=None, concentrationSaves=None, concentrationLast={
            "id": "x", "on": now["concentration"], "why": "let go", "due": [], "held": now["concentrationId"]})

    def still(self, hid):
        note = self.disk("characters", hid)["concentrationLast"]
        self.change(hid, concentration=note["on"], concentrationId=note["held"], concentrationLast=None)

    def holds(self, hid):
        now = self.disk("characters", hid)
        return now["concentration"], now["concentrationId"], [x["name"] for x in now.get("toGive") or []]


class Owed(Doors):
    def two(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001", level=2)
        self.cast("ann", "Bane", "b-1", "owed-0002")
        self.assertEqual(self.on("bob"), ["Haste"])

    def test_two_owed_are_taken_back_in_any_order(self):
        for order in (("owed-0001", "owed-0002"), ("owed-0002", "owed-0001")):
            for token in (None, self.dm):
                with self.subTest(order=order, dm=bool(token)):
                    self.two()
                    had, clock = self.disk("characters", "bob")["effects"], self.disk("characters", "ann")["toGive"][0]["was"]["concentrationClock"]
                    for act in order:
                        self.back("ann", act, token)
                        self.assertEqual(self.disk("characters", "bob")["effects"], had)
                    self.assertEqual((self.holds("ann"), self.disk("characters", "ann")["concentrationClock"]), (("Haste", "h-1", []), clock))
                    self.assertEqual(self.ended(), [])

    def test_three_with_the_middle_first(self):
        self.two()
        self.cast("ann", "Bless", "s-1", "owed-0003")
        for act in ("owed-0002", "owed-0001", "owed-0003"):
            self.back("ann", act)
            self.assertEqual(self.on("bob"), ["Haste"])
        self.assertEqual(self.holds("ann"), ("Haste", "h-1", []))

    def test_the_first_is_refused_while_the_second_is_owed(self):
        self.two()
        for token in (None, self.dm):
            self.assertIn("not concentrating on Hold Person", self.give("ann", "hold-person", "c4", act="owed-0001", token=token, want=409)["error"])
        self.back("ann", "owed-0001")
        self.back("ann", "owed-0002")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Haste", "h-1", [])))

    def test_the_first_for_nobody_is_still_a_casting(self):
        self.two()
        self.nobody("ann", "owed-0001")
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.back("ann", "owed-0002")
        self.assertEqual(self.holds("ann"), ("Hold Person", "p-1", []))

    def test_a_page_cannot_write_what_was_before(self):
        self.two()
        one, two = self.disk("characters", "ann")["toGive"]
        clock = {**one["was"]["concentrationClock"], "time": {"minutes": 9000}}
        for was in ({**one["was"], "concentrationClock": clock}, {**one["was"], "concentration": "Bless"}, {**one["was"], "concentrationId": "z"}):
            self.change("ann", toGive=[{**two, "was": was}])
            self.assertEqual(self.disk("characters", "ann")["toGive"][0]["was"], two["was"])
            self.change("ann", self.dm, toGive=[one, two])


class Slips(Doors):
    def owed(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001", level=2)

    def test_next_and_back_while_the_question_is_open(self):
        self.owed()
        self.fight(1, 2)
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.fight(1, 1)
        self.assertEqual(self.on("bob"), ["Haste"])
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Haste", "h-1", [])))

    def test_a_turn_further_back_ends_nothing(self):
        self.owed()
        self.fight(1, 0)
        self.assertEqual((self.on("bob"), self.ended()), (["Haste"], []))

    def test_taken_back_after_the_turn_she_can_say_that_she_still_has_it(self):
        self.owed()
        self.fight(1, 2)
        clock = self.disk("characters", "ann")["toGive"][0]["late"]["concentrationClock"]
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Worn out by Haste"], (None, None, [])))
        self.still("ann")
        ann = self.disk("characters", "ann")
        self.assertEqual((self.on("bob"), ann["concentrationId"], ann["concentrationClock"]), (["Haste"], "h-1", clock))

    def test_let_go_and_still_have(self):
        self.owed()
        self.let_go("ann")
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.still("ann")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Hold Person", "p-1", ["Hold Person"])))
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Haste", "h-1", [])))

    def test_let_go_and_taken_back(self):
        self.owed()
        self.let_go("ann")
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Haste", "h-1", [])))

    def test_who_was_struck_down_holds_nothing_by_taking_it_back(self):
        self.owed()
        self.change("ann", concentration=None, concentrationId=None, concentrationLast={"id": "x", "on": "Hold Person", "why": "down", "due": [], "held": "p-1"})
        self.back("ann", "owed-0001")
        ann = self.disk("characters", "ann")
        self.assertEqual((ann["concentration"], ann["concentrationLast"]["why"], ann["concentrationLast"]["held"]), (None, "down", "h-1"))
        self.still("ann")
        self.assertEqual(self.on("bob"), ["Haste"])

    def test_the_next_fight_ends_it_for_good(self):
        self.owed()
        self.fight(1, 2)
        self.fight(1, 0, fightId="f-2")
        one = self.disk("characters", "ann")["toGive"][0]
        self.assertEqual({"was", "late", "since"} & set(one), set())
        self.assertEqual([x for x in self.ended() if x[0] == "concentration_broken"], [("concentration_broken", "ann", "Haste")], "told once")

    def test_rage_comes_back_with_haste(self):
        for how in ("a turn", "let go"):
            with self.subTest(how):
                self.fight(1, 1, fightId=f"f-{how}")
                self.change("bob", self.dm, **RAGING)
                self.haste(fight=False)
                if how == "a turn":
                    self.fight(11, 1)
                else:
                    self.let_go("ann")
                self.assertEqual((self.on("bob"), self.disk("characters", "bob")["toggles"]["rage"]), (["Worn out by Haste"], "calm"))
                if how == "a turn":
                    self.fight(11, 0)
                else:
                    self.still("ann")
                now = self.disk("characters", "bob")
                self.assertEqual((self.on("bob"), now["toggles"]["rage"], [k for e in now["effects"] for k in e if k == "calmed"]), (["Haste"], "raging", []))

    def test_who_went_down_since_does_not_rage_again(self):
        self.down_to(0)

    def test_who_was_only_hurt_does(self):
        self.down_to(5)

    def down_to(self, hurt):
        self.fight(1, 1)
        self.change("bob", self.dm, **RAGING, hp={"current": 20, "max": 20}, effects=[])
        self.haste(fight=False)
        self.fight(11, 1)
        self.assertEqual((self.on("bob"), self.disk("characters", "bob")["toggles"]["rage"]), (["Worn out by Haste"], "calm"))
        self.change("bob", self.dm, hp={"current": hurt, "max": 20})
        self.fight(11, 0)
        self.assertEqual((self.on("bob"), self.disk("characters", "bob")["toggles"]["rage"]), (["Haste"], "raging" if hurt else "calm"))
        self.change("bob", self.dm, hp={"current": 9, "max": 20})      # healed, and still no Rage
        self.assertEqual(self.disk("characters", "bob")["toggles"]["rage"], "raging" if hurt else "calm")
        out = self.node("""const { stopped } = await import(`${at}/app/core/giving.js`);
          const bob = (hp, last) => stopped({ ...hero('barbarian', 5, [{ ...lay('haste')[0], calmed: { rage: 'raging' } }]), toggles: { rage: 'calm' },
            hp: { current: hp, max: 20 }, concentrationLast: { on: 'Bless', held: 'b', why: 'condition', by: 'e0-after', due: [] } }).hero;
          return [bob(given.hp), stopped({ ...bob(given.hp), hp: { current: 9, max: 20 } }).hero].map((b) => [b.toggles.rage, b.concentration ?? null]);""", hp=hurt)
        self.assertEqual(out, [["raging", "Bless"]] * 2 if hurt else [["calm", None]] * 2)

    def test_rage_that_ended_and_no_slip_stays_over(self):
        self.change("bob", self.dm, **RAGING)
        self.haste()
        self.fight(11, 1)
        self.fight(12, 1)
        self.assertEqual((self.on("bob"), self.disk("characters", "bob")["toggles"]["rage"]), ([], "calm"))


class Times(last.Last):
    def test_a_shorter_time_for_who_has_it_already(self):
        self.fight(1, 1)
        self.holding("ann", "Bless", "b-1")
        self.dm_gives("ann", "bless", "bob", time={"rounds": 20})
        self.dm_gives("ann", "bless", "bob", time={"rounds": 12})
        self.assertEqual(self.ends("bob", "Bless"), 13)
        self.give("ann", "bless", "bob")
        self.assertEqual(self.ends("bob", "Bless"), 13, "the same casting once more says nothing about its time")

    def extend(self, *who, day=None):
        self.fight(11, 1)
        self.assertEqual([self.on(h) for h in who], [[]] * len(who))
        self.note("ann", "extended")
        self.assertEqual([self.on(h) for h in who], [["Bless"]] * len(who))

    def test_extended_with_a_campaign_day_and_outside_the_fight(self):
        self.sandbox.write_record("campaigns", "k", {"id": "k", "name": "K", "day": 3})
        self.change("bob", self.dm, campaignId="k")
        self.holding("ann", "Bless", "b-1")
        self.dm_gives("ann", "bless", "eve")                  # before the fight, and in none
        self.fight(1, 1)
        self.give("ann", "bless", "bob", "cid")
        self.dm_gives("ann", "bless", "c4", time={"rounds": 2})
        self.assertEqual((self.only("bob", "Bless")["day"], "ends" in self.only("eve", "Bless")), (3, False))
        self.extend("bob", "cid", "eve")
        self.assertEqual((self.only("bob", "Bless")["day"], self.ends("bob", "Bless"), self.ends("cid", "Bless")), (3, 21, 21))
        self.assertTrue(self.disk("encounters", "current")["effects"]["c4"][0]["over"], "not who had it for less")
        self.fight(20, 1)
        self.assertEqual(self.on("bob"), ["Bless"])
        self.fight(21, 1)
        self.assertEqual([self.on(h) for h in ("bob", "cid", "eve")], [[]] * 3)
        self.note("ann", "extended")
        self.assertEqual([self.on(h) for h in ("bob", "cid", "eve")], [["Bless"]] * 3, "and once more")

    def test_who_got_it_after_that_for_less_has_less(self):
        self.fight(1, 1)
        self.holding("ann", "Bless", "b-1")
        self.give("ann", "bless", "bob")
        self.extend("bob")
        self.fight(12, 1)
        self.dm_gives("ann", "bless", "cid", time={"rounds": 3})
        self.fight(15, 1)
        self.assertEqual((self.on("bob"), self.on("cid")), (["Bless"], []))
        self.fight(15, 2)
        self.assertEqual(self.on("cid"), [])

    def test_the_dms_time_is_what_goes_on(self):
        self.fight(1, 1)
        self.holding("ann", "Bless", "b-1")
        self.dm_gives("ann", "bless", "bob", time={"rounds": 20})
        self.fight(21, 1)
        self.note("ann", "extended")
        self.assertEqual(self.ends("bob", "Bless"), 41)


class ASilentScreen(last.AloneAtThisComputer):
    def test_a_fight_nobody_plays_any_more_wears_nobody_out(self):
        self.clock(self.solo("ann", "bob"))
        with mock.patch.object(serve.time, "monotonic", return_value=time.monotonic() + 660):
            self.lets_go()
        self.assertEqual(self.on("bob"), [])


class BothTheSame(unittest.TestCase):
    """The same numbers from giving.py and giving.js for what is new."""
    node, SETUP = rules.TheSheet.node, last.WithoutAServer.SETUP

    def test_owed_in_any_order_and_slips(self):
        out = self.node(self.SETUP + """
          const { giveBack, heldNow } = await import(`${at}/app/core/owed.js`);
          const got = [];
          const start = async () => { for (const id of Object.keys(all)) delete all[id];
            put('ann', holding('Haste', 'h')); put('bob', { classes: [{ class: 'barbarian', level: 5 }], toggles: { rage: 'raging' } });
            was = null; settle(fight(1)); await give('haste', 'ann', 'bob', fight(1)); };
          const cast = (spell, id) => { all.ann = { ...all.ann, ...holding(spell, id), concentrationClock: { id, name: spell, level: 1 },
            toGive: [...(all.ann.toGive || []), { act: id, name: spell, held: id, was: heldNow(all.ann) }] }; settle(fight(1)); };
          const back = (id) => { all.ann = giveBack(all.ann, id).hero; settle(was); };
          const say = () => got.push([on('bob'), all.bob.toggles.rage, all.ann.concentration]);
          for (const order of ['pb', 'bp']) { await start(); cast('Hold Person', 'p'); cast('Bane', 'b'); for (const id of order) { back(id); say(); } }
          await start(); cast('Hold Person', 'p'); settle(fight(1, 1)); say(); settle(fight(1)); say(); back('p'); say();
          return got;""")
        haste = [["Haste"], "raging", "Haste"]
        self.assertEqual(out, [[["Haste"], "raging", "Bane"], haste, [["Haste"], "raging", "Hold Person"], haste,
                               [["Worn out by Haste"], "calm", "Hold Person"], [["Haste"], "raging", "Hold Person"], haste])

    def test_extended_with_a_day_and_a_shorter_time(self):
        out = self.node(self.SETUP + """globalThis.document = { addEventListener() {}, documentElement: {} };
          const { takeBack } = await import(`${at}/app/modes/combat/focus.js`);
          put('ann', holding('Bless', 'b')); put('bob'); put('cid'); put('eve');
          await give('bless', 'ann', 'eve', null); settle(fight(1)); await give('bless', 'ann', 'bob', fight(1)); await give('bless', 'ann', 'cid', fight(1), { rounds: 3 });
          all.bob.effects[0].day = 3;
          settle(fight(4)); settle(fight(11)); const got = [];
          for (const r of [11, 21]) { all.ann = takeBack(all.ann, all.ann.concentrationLast.id).hero; settle(fight(r));
            got.push([on('bob'), on('cid'), on('eve'), all.bob.effects[0].day]); settle(fight(r + 10)); }
          put('kim'); const f = fight(1, 0, ['ann', 'kim']); await give('bless', 'ann', 'kim', f, { rounds: 20 }); await give('bless', 'ann', 'kim', f, { rounds: 12 });
          got.push(all.kim.effects[0].ends.round); return got;""")
        self.assertEqual(out, [[["Bless"], [], ["Bless"], 3]] * 2 + [13])


class OnThisDevice(effects.Effects):
    def local(self, *heroes, **camp):
        page = self.page(role="player")
        page.goto(f"{self.base}/?storage=memory#combat")
        page.wait_for_selector("main button:text-is('New encounter')")
        page.evaluate("""async ([heroes, camp]) => { const { db } = await import('/core/db.js');
          for (const h of heroes) await db.put('characters', h);
          await db.put('campaigns', { id: 'k', name: 'K', day: 3, ...camp });
          (await import('/core/store.js')).setState({ characters: await db.list('characters') }); }""", [list(heroes), camp])
        return page

    def test_the_gift_closes_the_debt(self):
        hero = lambda hid, **more: {**self.disk("characters", hid), **more}  # noqa: E731
        for row in (False, True):
            with self.subTest(row=row):
                ann = hero("ann", campaignId="k", concentration="Bane", concentrationId="b", toGive=[
                    {"act": "a-0000001", "name": "Bane", "spell": "bane", "level": 1, "held": "b", "was": {"concentration": "Bless", "concentrationId": "s"}}])
                page = self.local(ann, hero("bob", campaignId="k"))
                out = page.evaluate("""async (row) => { const { db } = await import('/core/db.js'); const { hand } = await import('/core/hand.js');
                  let lain = null;
                  const rows = { fight: { fightId: 'f', started: true, round: 1, turn: 0, combatants: [{ id: 'c0', name: 'Ann', characterId: 'ann' }, { id: 'c1', name: 'Orc' }] }, keep: (e) => { lain = e; } };
                  await hand({ act: 'a-0000001', do: 'give', key: 'bane', by: 'ann', level: 1, to: [row ? { row: 'c1' } : { hero: 'bob' }] }, row ? rows : null);
                  const ann = await db.get('characters', 'ann'); const bob = await db.get('characters', 'bob');
                  return [ann.toGive, ann.concentration, (row ? lain.c1 : bob.effects).map((e) => e.name),
                    (await db.queryEvents({ type: 'concentration_broken' })).map((e) => e.payload.spell)]; }""", row)
                self.assertEqual(out, [None, "Bane", ["Bane"], ["Bless"]])


    def test_a_new_day_ends_it_for_the_caster_too(self):
        for row in (False, True):
            with self.subTest(row=row):
                hold = {"concentration": "Bless", "concentrationId": "s", "concentrationClock": {"id": "s", "name": "Bless", "level": 1}}
                page = self.local({**self.disk("characters", "ann"), "campaignId": "k", **hold}, {**self.disk("characters", "bob"), "campaignId": "k"})
                out = page.evaluate("""async (row) => { const { db, changeRecord } = await import('/core/db.js'); const { hand } = await import('/core/hand.js');
                  const rows = { fight: { fightId: 'f', started: false, round: 0, turn: 0, combatants: [{ id: 'c0', name: 'Ann', characterId: 'ann' }, { id: 'c1', name: 'Guard' }] }, keep() {} };
                  await hand({ act: 'a-0000002', do: 'give', key: 'bless', by: 'ann', level: 1, to: [row ? { row: 'c1' } : { hero: 'bob' }] }, row ? rows : null);
                  const before = (await db.get('characters', 'ann')).concentration;
                  await changeRecord('campaigns', await db.get('campaigns', 'k'), (c) => ({ ...c, day: 4 }));
                  for (let i = 0; i < 40 && (await db.get('characters', 'ann')).concentration; i += 1) await new Promise((ok) => setTimeout(ok, 50));
                  return [before, (await db.get('characters', 'ann')).concentration]; }""", row)
                self.assertEqual(out, ["Bless", None])


class TheEndOfASoloFight(effects.Effects):
    solo, haste_on_kim = effects.Alone.solo, effects.Alone.haste_on_kim

    def test_it_is_told_when_nobody_has_anything_any_more(self):
        page = self.solo("combat")
        heard = []
        page.on("request", lambda r: heard.append(r.post_data_json["fight"]) if r.method == "POST" and r.url.endswith("/api/give")
                and (r.post_data_json or {}).get("do") == "clock" else None)
        self.haste_on_kim(page)
        self.came(lambda: any(f and f["started"] for f in heard), True)
        page.evaluate("""async () => { const { db, changeRecord } = await import('/core/db.js'); const { getState, setState } = await import('/core/store.js');
          for (const c of await db.list('characters')) await changeRecord('characters', c, (x) => ({ ...x, effects: [], concentration: null, concentrationId: null }));
          setState({ characters: (await db.list('characters')).map((c) => ({ ...c, effects: [] })), encounter: { ...getState().encounter, effects: {} } }); }""")
        page.click("main button:text-is('End encounter')")
        self.came(lambda: bool(heard[-1] and heard[-1]["started"]), False)


class AtATable(doors.Doors, screens.Table):
    def test_the_dms_time_lasts_over_a_rest(self):
        self.table()
        hp = self.disk("characters", "ann")["hp"]
        for time_, kind, stays in (({"minutes": 480}, "Short", True), ({"rounds": 10}, "Short", False), ({}, "Long", True), ({"minutes": 480}, "Long", False)):
            with self.subTest(time=time_, kind=kind):
                self.give("ann", concentration="Bless", concentrationId=f"b-{len(time_)}{kind}{stays}", concentrationClock=None, effects=[], hp=hp)
                self.give("bob")
                self.request("POST", "/api/give", {"act": f"act-{kind}-{stays}-000", "do": "give", "key": "bless", "by": "ann",
                                                   "to": [{"hero": "bob"}], "time": time_}, token=self.dm)
                self.assertEqual(self.has("bob"), ["Bless"])
                ann = self.phone("ann", self.ann)
                ann.click("[data-door='rest']")
                ann.click(f".action-sheet button:text-is('{kind} rest')")
                if kind == "Short":
                    ann.click(".action-sheet button:text-is('Take the rest')")
                self.told(ann, f"{kind} rest taken")
                self.came(lambda: (self.disk("characters", "ann").get("concentration"), self.has("bob")), ("Bless", ["Bless"]) if stays else (None, []))
                ann.close()

    def test_what_was_used_up_since_costs_what_it_cost(self):
        a = self.disk("characters", "ann")
        self.keep("characters", {**a, "abilities": {**a["abilities"], "cha": 16}, "classes": [{"class": "bard", "level": 5}], "hasMaterials": ["focus"]})
        self.table()
        ann = self.phone("ann", self.ann)
        ann.route("**/api/give", lambda r: (r.fetch(), r.abort()))
        doors.hero_page(ann, "features")
        ann.locator("details.feature summary", has_text="Bardic Inspiration").first.click()
        ann.click(".give-at")
        self.pick(ann, "Bob")
        self.shows(ann, "Sent again", ".action-sheet")
        self.assertEqual((self.has("bob"), self.disk("characters", "ann").get("toGive")), (["Bardic Inspiration"], None), "closed with the gift")
        self.give("bob")                                  # he has used the die
        left = self.disk("characters", "ann")["resourceState"]
        ann.click(".action-sheet button:text-is('Cancel')")
        self.told(ann, "Bardic Inspiration given")
        self.assertEqual(self.disk("characters", "ann")["resourceState"], left)

    def test_an_act_of_another_page_is_not_said_to_go_to_somebody_new(self):
        self.table()
        self.give("ann", slotState={"2": 1}, toGive=[{"act": "a-other-0001", "name": "Aid", "spell": "aid", "level": 2, "took": {"slot": 2}}])
        ann = self.phone("ann", self.ann)
        self.overview(ann)
        self.press(ann, "Give it", PANEL)
        ann.wait_for_selector(".give-who")
        self.request("POST", "/api/give", {"act": "a-other-0001", "do": "give", "key": "aid", "by": "ann", "level": 2, "to": [{"hero": "bob"}]}, token=self.ann)
        self.pick(ann, "Kim")
        self.told(ann, "Bob has Aid already")
        self.assertEqual((self.has("kim"), self.spent()), ([], {"2": 1}))

    def test_two_owed_on_the_screen(self):
        a = self.disk("characters", "ann")
        known = ["haste", "hold-person", "bane"]
        self.keep("characters", {**a, "classes": [{"class": "wizard", "level": 9}], "hasMaterials": ["focus"], "spells": {"known": known, "prepared": known}})
        self.table()
        ann = self.phone("ann", self.ann)
        self.cast(ann, "Haste")
        self.pick(ann, "Bob")
        self.came(lambda: self.has("bob"), ["Haste"])
        for spell, level in (("Hold Person", 2), ("Bane", 1)):
            ann.wait_for_timeout(700)
            self.cast(ann, spell, level=level)
            self.anyway(ann)
            ann.wait_for_selector(".give-who")
            ann.reload()
            ann.wait_for_selector("main .hero-vitals")
        self.overview(ann)
        self.press(ann, "Give it", f"{PANEL} .given-mine:has-text('Hold Person is paid')")
        self.pick(ann, "Goblin 5")
        self.shows(ann, "What Hold Person cost is back.", "#toast")
        self.press(ann, "Take it back", f"{PANEL} .given-mine:has-text('Bane is paid')")
        self.shows(ann, "What Bane cost is back.", "#toast")
        self.assertEqual((self.has("bob"), self.disk("characters", "ann")["concentration"], self.spent()), (["Haste"], "Haste", {"3": 1}))
        self.shows(ann, "Your Haste is on Bob.", PANEL)


if __name__ == "__main__":
    unittest.main()
