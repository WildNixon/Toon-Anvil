"""The rules of a table where they are played: the fight, the rests, critical
hits, dying, and a natural 20 or 1.

The shipped modules are asked in node, with the shipped file of rules. What a
rule does is held to the words of its record and to a sum made here. The
browser tests are the parts only a screen has.
"""
from __future__ import annotations

import json
import unittest

import tests.test_link as link
from tests.test_items import NODE, ask, data
from tests.test_link import Browser, hero
from tests.test_tablerules import setUpModule, tearDownModule  # noqa: F401  (the browser is lent)

FILE = data("table-rules.json")
RULE = {r["id"]: r for r in FILE["rules"]}
# Dice that fall as they are told, and the last of them again and again.
DICE = """const T = await import(app + 'core/tablerules.js'); const book = await read('table-rules.json');
  const lay = (set, seen = T.RULES_VERSION) => T.joinRules(book, { v: 1, seen, set, own: [] });
  const falls = (...faces) => { const all = [...faces]; const die = () => (all.length > 1 ? all.shift() : all[0]); die.left = all; return { die, next: die, int: die }; };
  const say = (x) => console.log(JSON.stringify(x));
"""
ROWS = """const row = (id, side, initMod, init = null, more = {}) => ({ id, name: id, side, initMod, init, ...more });
"""


def built(rid, key=None):
    """Is it the app's by now, as the file says?"""
    r = RULE[rid]
    return not r.get("waits") and not (key and next(s for s in r["settings"] if s["key"] == key).get("waits"))


@unittest.skipUnless(NODE, "needs node")
class TheFight(unittest.TestCase):
    def test_the_file_says_they_are_built(self):
        self.assertTrue(built("flanking"))
        self.assertTrue(built("opportunity-attacks"))
        self.assertTrue(built("initiative", "rolls"))
        self.assertTrue(built("initiative", "ties"))

    def test_who_wins_a_tie(self):
        got = ask(DICE + ROWS + """const F = await import(app + 'core/fight.js');
          const all = () => [row('Ann', 'ally', 1, 12), row('Orc', 'enemy', 3, 12), row('Bo', 'ally', 0, 12), row('Rat', 'enemy', 5, 9), row('Imp', 'enemy', 0, 12)];
          const order = (...a) => F.sortOrder(all(), ...a).map((c) => c.id);
          const moved = all(); moved[4].ord = -1;
          say([order(), order('better'), order('heroes'), order('foes'), F.sortOrder(moved, 'heroes').map((c) => c.id)])""")
        book = ["Orc", "Ann", "Bo", "Imp", "Rat"]
        self.assertEqual(got[:2], [book, book])
        self.assertEqual(got[2], ["Ann", "Bo", "Orc", "Imp", "Rat"])
        self.assertEqual(got[3], ["Orc", "Imp", "Ann", "Bo", "Rat"])
        self.assertEqual(got[4][0], "Imp", "a place the DM gave by hand comes first")

    def test_each_side_rolls_once(self):
        got = ask(DICE + ROWS + """const F = await import(app + 'core/fight.js');
          const all = () => [row('Ann', 'ally', 5), row('Bo', 'ally', 0, 19, { initBy: 'player' }), row('Orc', 'enemy', 9), row('Rat', 'enemy', 0), row('Cat', 'ally', 0, 3, { initBy: 'dm' })];
          const go = (ties, ...faces) => { const list = all(); F.rollSides(list, ties, falls(...faces)); return F.sortOrder(list, ties).map((c) => [c.id, c.init]); };
          const one = all(); F.rollSides(one, 'better', falls(4, 15));
          const late = row('Late', 'enemy', 2); const alone = [row('X', 'ally', 3)];
          say([go('better', 4, 15), go('better', 7, 7, 2, 11), go('heroes', 7, 7), go('foes', 7, 7),
            F.sideNumber(one, late), F.sideNumber(one, row('L', 'ally', 0)), F.sideNumber(alone, late)])""")
        self.assertEqual(dict(got[0]), {"Ann": 4, "Bo": 4, "Orc": 15, "Rat": 15, "Cat": 3})
        self.assertEqual([x[0] for x in got[0]], ["Orc", "Rat", "Ann", "Bo", "Cat"])
        self.assertEqual(dict(got[1]), {"Ann": 2, "Bo": 2, "Orc": 11, "Rat": 11, "Cat": 3}, "a tie is rolled again")
        self.assertEqual([x[0] for x in got[2]], ["Ann", "Bo", "Orc", "Rat", "Cat"])
        self.assertEqual([x[0] for x in got[3]], ["Orc", "Rat", "Ann", "Bo", "Cat"])
        self.assertEqual(got[4:], [15, 4, None])

    def test_what_flanking_gives(self):
        got = ask(DICE + """const F = await import(app + 'core/fight.js');
          const on = (gives) => lay({ flanking: { on: true, settings: { gives } } });
          say([F.flankGives(undefined), F.flankGives(lay({})), F.flankGives(on('adv')), F.flankGives(on('plus2')), F.flankGives(on('plus1'))])""")
        self.assertEqual(got[:2], [None, None])
        self.assertEqual([(g["advantage"], g["plus"]) for g in got[2:]], [(True, 0), (False, 2), (False, 1)])

    def test_the_tick_goes_with_the_roll_to_the_dm(self):
        got = ask(DICE + """const F = await import(app + 'core/fight.js'); const A = await import(app + 'core/heroacts.js');
          const atk = { name: 'Sword', kind: 'weapon', melee: true, attackBonus: 5, damage: '1d8', damageBonus: 3, damageTypes: ['slashing'] };
          const give = (gives) => F.flankGives(lay({ flanking: { on: true, settings: { gives } } }));
          const swing = (flank, ...f) => A.rollAttack(atk, { name: 'Ann', features: [] }, { flank, rng: falls(...f) });
          const plain = swing(null, 9, 4); const two = swing(give('plus2'), 9, 4); const adv = swing(give('adv'), 9, 14, 4);
          const line = (r) => ({ id: 'e1', type: 'attack', ts: new Date().toISOString(), fightId: 'f', characterId: 'ann', payload: r.events[0].payload });
          const open = (r) => F.openHits([line(r)], { started: true, fightId: 'f' })[0].flank;
          say([plain.roll.total, two.roll.total, adv.roll.total, adv.roll.faces.length, 'flank' in plain.events[0].payload, open(plain) ?? null, open(two), open(adv), atk.attackBonus])""")
        self.assertEqual(got, [14, 16, 19, 2, False, None, "+2", "Advantage", 5])


CASS = """const E = await import(app + 'core/engine.js');
  const cass = (left, more = {}) => ({ level: 5, hp: { current: 9, max: 38 }, mods: { con: 2 }, exhaustion: 3, resources: [],
    hitDice: { pools: [{ class: 'fighter', name: 'Fighter', die: 10, max: 3, left: left[0] }, { class: 'wizard', name: 'Wizard', die: 6, max: 2, left: left[1] }] }, ...more });
  const hero = { hp: { current: 9 }, exhaustion: 3, conditions: [], resourceState: { Rage: 0 }, slotState: { 1: 2 } };
  const night = (d, rest, more = {}) => E.longRest(hero, d, { rest, rng: falls(4), ...more }).patch;
"""


@unittest.skipUnless(NODE, "needs node")
class TheRests(unittest.TestCase):
    def test_the_file_says_they_are_built(self):
        for key in ("hitPoints", "hitDice", "exhaustion", "shortRests", "length", "safe"):
            self.assertTrue(built("rests", key), key)

    def test_a_night_by_the_book_is_as_it_was(self):
        got = ask(DICE + CASS + """const d = cass([0, 1]); const law = T.settingsOf(lay({}), 'rests');
          say([night(d), night(d, law), law])""")
        self.assertEqual(got[0], got[1])
        self.assertEqual((got[0]["hp"]["current"], got[0]["hitDice"]["spent"], got[0]["hitDice"]["remaining"], got[0]["exhaustion"]), (38, {}, 5, 2))
        self.assertEqual(got[2], {**RULE["rests"]["book"]["settings"], "on": True})

    def test_a_long_rest_that_heals_nothing_takes_hit_dice(self):
        got = ask(DICE + CASS + """const r = { hitPoints: 'none', hitDice: 'none', exhaustion: 0 };
          const slept = night(cass([2, 1]), r); const spent = night(cass([2, 1]), r, { dice: { fighter: 2, wizard: 9 } });
          const line = E.longRest(hero, cass([2, 1]), { rest: r, rng: falls(4), dice: { fighter: 2 } }).events[0];
          say([slept, spent, line])""")
        slept, spent, line = got
        self.assertEqual((slept["hp"]["current"], slept["hp"]["temp"], slept["exhaustion"], slept["slotState"], slept["resourceState"]), (9, 0, 3, {}, {}))
        self.assertEqual((slept["hitDice"]["spent"], slept["hitDice"]["remaining"]), ({"fighter": 1, "wizard": 1}, 3))
        # Two d10 and the one d6 that is left, a 4 on each, and Constitution 2.
        self.assertEqual((spent["hp"]["current"], spent["hitDice"]["spent"], spent["hitDice"]["remaining"]), (9 + 18, {"fighter": 3, "wizard": 2}, 0))
        self.assertEqual(line["payload"], {"healed": 12, "hitDiceSpent": 2})

    def test_half_the_hit_dice_come_back_the_largest_first(self):
        got = ask(DICE + CASS + """const half = { hitDice: 'half' };
          const one = (left) => { const p = night(cass(left), half).hitDice; return [p.spent, p.remaining]; };
          const small = cass([0, 0]); small.level = 1; small.hitDice.pools = [{ class: 'rogue', name: 'Rogue', die: 8, max: 1, left: 0 }];
          say([one([0, 0]), one([2, 0]), one([3, 2]), night(small, half).hitDice.remaining, E.nightDice(cass([0, 0]), half).map((p) => p.left),
            night(cass([0, 0]), { hitPoints: 'none', hitDice: 'half' }, { dice: { fighter: 2 } }).hitDice])""")
        self.assertEqual(got[0], [{"fighter": 1, "wizard": 2}, 2], "half of 5 is 2")
        self.assertEqual(got[1], [{"fighter": 0, "wizard": 1}, 4])
        self.assertEqual(got[2], [{"fighter": 0, "wizard": 0}, 5])
        self.assertEqual(got[3], 1, "at least one comes back")
        self.assertEqual(got[4], [2, 0])
        self.assertEqual((got[5]["spent"], got[5]["remaining"]), ({"fighter": 3, "wizard": 2}, 0), "what comes back can be spent at once")

    def test_how_much_exhaustion_a_night_eases(self):
        got = ask(DICE + CASS + "say([0, 1, 2].map((exhaustion) => night(cass([0, 0]), { exhaustion }).exhaustion))")
        self.assertEqual(got, [3, 2, 1])

    def test_short_rests_are_counted_by_the_day_and_the_night(self):
        got = ask(DICE + """const A = await import(app + 'core/heroacts.js');
          const e = (type, characterId = null, campaignId = 'camp') => ({ type, characterId, campaignId });
          const n = (...log) => A.shortRestsToday(log, 'ann', 'camp');
          say([n(), n(e('rest_short', 'ann'), e('rest_short', 'bo'), e('rest_short', 'ann')), n(e('rest_short', 'ann'), e('day_advanced'), e('rest_short', 'ann')),
            n(e('rest_short', 'ann'), e('rest_long', 'ann')), n(e('rest_short', 'ann'), e('rest_long', 'bo')), n(e('rest_short', 'ann'), e('day_advanced', null, 'other'))])""")
        self.assertEqual(got, [0, 2, 1, 0, 1, 1])

    def test_what_a_rest_is_at_this_table(self):
        got = ask(DICE + """const A = await import(app + 'core/heroacts.js');
          const w = (s, kind) => A.restWords(T.settingsOf(lay({ rests: { settings: s } }), 'rests'), kind);
          say([w({}, 'long'), w({}, 'short'), w({ length: 'slow' }, 'short'), w({ length: 'slow' }, 'long'), w({ length: 'quick', safe: true }, 'long'), w({ safe: true }, 'short'), A.restWords(undefined, 'long')])""")
        self.assertEqual(got, [[], [], ["A short rest takes a night at this table."], ["A long rest takes a week at this table."],
                               ["A long rest takes 1 hour at this table.", "A long rest needs a safe place here. Ask the DM if this is one."], [], []])


class TheFightOnScreens(Browser):
    def lay(self, rules, **more):
        got = self.put("/api/campaigns/camp", {"id": "camp", "name": "Camp", "active": True, "day": 1,
                                               "tableRules": {"v": 1, "seen": 1, "set": rules, "own": []}, **more}, token=self.dm)
        self.assertEqual(got.status, 200, got.raw)

    def host(self):
        out = self.post("/api/table/open", {"name": "DM", "campaignId": "camp"}).body
        self.dm, self.code = out["token"], out["code"]
        self.post("/api/table/start", {}, token=self.dm)

    def test_the_sheet_offers_the_short_rests_the_table_allows(self):
        self.host()
        self.lay({"rests": {"settings": {"shortRests": 1, "hitPoints": "none", "length": "slow"}}})
        self.sandbox.write_record("characters", "kim", hero("kim", "Kim Ironhand", hp=5))
        kim = self.seat("Kim", "kim")
        page = self.page(token=kim, last="kim")
        page.goto(self.base + "/#sheet")
        short = page.locator("#view button:text-is('Short rest')").first
        said = page.locator("#view .hero-rests-said").first
        said.wait_for()
        self.assertEqual(said.inner_text(), "The table allows 1 short rest a day.")
        short.click()
        sheet = page.locator(".sheet-act:text-is('Take the rest')")
        sheet.wait_for()
        self.assertIn("A short rest takes a night at this table.", page.locator("body").inner_text())
        sheet.click()
        page.wait_for_function("() => /You have taken it/.test(document.querySelector('#view .hero-rests-said')?.textContent || '')")
        self.assertTrue(short.is_disabled())
        # The day turns: it is there again, on the phone that heard of it.
        self.post("/api/events", [{"id": "d2", "type": "day_advanced", "ts": "2026-01-01T00:00:00.000Z", "characterId": None, "campaignId": "camp", "payload": {"day": 2}}], token=self.dm)
        self.lay({"rests": {"settings": {"shortRests": 1, "hitPoints": "none", "length": "slow"}}}, day=2)
        page.wait_for_function("() => ![...document.querySelectorAll('#view button')].find((b) => b.textContent === 'Short rest').disabled")
        page.locator("#view button:text-is('Long rest')").first.click()
        sheet.wait_for()
        text = page.locator("body").inner_text()
        self.assertIn("A long rest takes a week at this table.", text)
        self.assertIn("gives no hit points back here", text)

    def test_a_player_ticks_flanking_and_the_dm_sees_it(self):
        self.host()
        self.lay({"flanking": {"on": True, "settings": {"gives": "plus2"}}})
        kim = self.seat("Kim", "kim")
        page = self.page(token=kim, last="kim")
        page.goto(self.base + "/#sheet")
        page.wait_for_selector("#view [data-rendered='sheet']")
        box = page.locator("#view input[type=checkbox][aria-label='Flanking']").first
        box.wait_for(state="attached")
        self.assertFalse(box.is_checked())
        page.evaluate("""() => { const b = document.querySelector("#view input[type=checkbox][aria-label='Flanking']"); b.click(); }""")
        page.evaluate("""async () => { const x = await import('/modes/sheet/extras.js'); const { getState } = await import('/core/store.js');
          const d = getState().derived; const res = await x.swing(d.attacks.find((a) => a.melee || a.kind === 'unarmed'), d);
          const { log } = await import('/core/events.js'); for (const e of res.events) await log(e.type, e.payload); }""")
        lines = [e for e in self.get("/api/events", token=self.dm).body if e["type"] == "attack"]
        self.assertEqual([e["payload"].get("flank") for e in lines], ["+2"])

    def test_a_change_waits_for_the_end_and_the_next_roll_reads_it(self):
        self.host()
        self.lay({})
        self.seat("Kim", "kim")
        page = self.page(token=self.dm, role="dm")
        page.goto(self.base + "/#dm")
        got = page.evaluate("""async () => {
          const wait = async (is) => { for (let i = 0; i < 100 && !is(); i += 1) await new Promise((ok) => { setTimeout(ok, 100); }); return is(); };
          const { getState } = await import('/core/store.js'); await wait(() => getState().tableRules);
          const r = await import('/modes/dm/runner.js'); const D = await import('/core/ruledesk.js'); const T = await import('/core/tablerules.js');
          const { activeCampaign } = await import('/core/campaign.js');
          const sides = () => T.settingsOf(getState().tableRules, 'initiative').rolls;
          const field = () => { r.addCustom({ name: 'A', initMod: 40 }); r.addCustom({ name: 'B', initMod: -40 }); };
          field(); await r.startFight(); const out = [sides(), new Set(r.state.combatants.map((c) => c.init)).size];
          await D.changeRule(await D.readDesk(await activeCampaign()), 'initiative', { settings: { rolls: 'sides' } }, { fight: { fightId: r.state.fightId, started: true }, after: true });
          out.push(sides()); await r.endFight(); out.push(sides());
          field(); await r.startFight(); out.push(new Set(r.state.combatants.map((c) => c.init)).size); return out; }""")
        self.assertEqual(got, ["groups", 2, "groups", "sides", 1])

    def test_whose_phone_is_behind_stands_above_the_order(self):
        self.host()
        self.lay({"flanking": {"on": True}})
        self.seat("Kim", "kim")
        page = self.page(token=self.dm, role="dm")
        page.goto(self.base + "/#dm")
        got = page.evaluate("""async () => {
          const wait = async (is) => { for (let i = 0; i < 100 && !is(); i += 1) await new Promise((ok) => { setTimeout(ok, 100); }); return is(); };
          const { getState } = await import('/core/store.js'); await wait(() => getState().tableRules);
          const { db } = await import('/core/db.js'); const r = await import('/modes/dm/runner.js'); const desk = await import('/modes/dm/fightdesk.js');
          const S = await import('/core/session.js'); await S.refresh(); const now = S.current().rules;
          const put = (id, type, rules, more = {}) => db.appendEvents([{ id, type, ts: new Date().toISOString(), characterId: type === 'roll' ? 'kim' : null, campaignId: 'camp', payload: { kind: 'check', label: 'x', total: 5 }, ...(rules ? { rules } : {}), ...more }]);
          const lines = async () => { await r.hearPhones(); return desk.top({ characters: getState().characters, sources: {}, monsters: [], redraw() {} }).map((n) => n.textContent).filter((t) => t.includes('phone')); };
          const out = []; await put('a1', 'roll', 'old'); out.push(await lines());
          await put('a2', 'roll', now); out.push(await lines());
          await put('a3', 'roll', 'older'); await put('a4', 'rule_changed', null, { payload: { rule: 'flanking', on: true } }); out.push(await lines());
          return out; }""")
        self.assertEqual((len(got[0]), got[1], got[2]), (1, [], []), got)
        self.assertRegex(got[0][0], r"^Kim.*'s phone has not got the newest rules of this table yet\..* load the app again\.")
        self.assertNotIn(";", got[0][0])


if __name__ == "__main__":
    unittest.main()
