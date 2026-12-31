"""What clings to a hero: what the file holds, how one goes on from save to save,
what the hero's sheet says of it, and the presses on the DM's Screen with a
player's phone beside it. The app says what is due and moves nobody by itself.
"""
from __future__ import annotations

import unittest

from tests._harness import table  # noqa: F401  (puts tools/ on the path)
from tests.test_items import NODE, ask, data
from tests.test_v37_fight import Table, setUpModule, shoot, tearDownModule  # noqa: F401  (the browser is lent)
from tools import giving

THINGS = data("afflictions.json")["things"]
RULES = {r["id"]: r for r in data("table-rules.json")["rules"]}
CORE = "const A = await import(app + 'core/afflictions.js'); const say = (x) => console.log(JSON.stringify(x));"


class TheFile(unittest.TestCase):
    def test_every_rule_has_its_own_and_no_other(self):
        want = {i for i, r in RULES.items() if "dm:cling" in r.get("hooks", [])} - {"slots-drained"}      # that one is a press
        self.assertEqual({t["rule"] for t in THINGS}, want)
        self.assertEqual(len({t["id"] for t in THINGS}), len(THINGS))
        self.assertEqual(len({t["name"].lower() for t in THINGS}), len(THINGS), "the effect on the sheet goes by its name")

    def test_plain_words(self):
        for t in THINGS:
            for text in [t["name"], t["says"], t["cure"], *(s["says"] for s in t["steps"]), t.get("hit", {}).get("says", "")]:
                with self.subTest(text):
                    self.assertLess(len(text), 200)
                    self.assertNotRegex(text, r"[;!–—]| - ")

    @unittest.skipUnless(NODE, "needs node")
    def test_every_step_is_one_the_server_takes_and_a_sheet_can_count(self):
        got = ask(CORE + """const T = await import(app + 'core/tilts.js'); const f = await read('afflictions.json');
          say(f.things.map((t) => { const thing = A.madeFor(t, { ability: 'str', number: 10, most: 30 });
            return [t.id, thing.steps.map((s, i) => A.effectOf({ thing, step: i + 1 })), thing.steps.flatMap((s) => (s.rules || []).filter((r) => r.on && !T.readRolls(r.on)).map((r) => r.on)), thing.hit || null]; }))""")
        for rid, steps, unread, hit in got:
            with self.subTest(rid):
                self.assertEqual(unread, [], "every roll it names is one the app knows")
                for e in [*steps, {"own": {**hit, "harm": True}, "time": hit["time"]} if hit else None]:
                    if e:
                        self.assertEqual(giving.own_effect(e["own"])["rules"], e["own"]["rules"])
                        self.assertEqual(giving.plain_time(e["time"]), e["time"])
                        self.assertNotIn("{", e["own"]["says"])
        self.assertEqual({r: s[1]["own"]["rules"] for r, s, *_ in got if r == "drained-life"}, {"drained-life": [{"type": "hp_less", "value": 15}]})


@unittest.skipUnless(NODE, "needs node")
class HowItGoes(unittest.TestCase):
    def test_a_save_each_day(self):
        got = ask(CORE + """const thing = { save: { ability: 'con', dc: 12 }, every: 'day', passes: 2, steps: [{ says: 'a' }, { says: 'b' }, { says: 'c' }] };
          const ill = { thing, step: 1, good: 0, day: 3, at: '' }; const on = (day) => ({ day, nights: [] });
          const go = (x, ...how) => { for (const [w, d] of how) x = x && A.after(x, w, on(d)); return x && [x.step, x.good, x.day]; };
          say([A.dueOf(ill, on(3)), A.dueOf(ill, on(6)), A.dueOf(ill, on(1)), go(ill, ['failed', 3]), go(ill, ['failed', 4]), go(ill, ['failed', 9], ['failed', 9], ['failed', 9]),
            go(ill, ['failed', 4], ['made', 5]), go(ill, ['failed', 4], ['made', 5], ['made', 6]), go(ill, ['made', 4], ['made', 5]), go(ill, ['made', 4], ['failed', 5], ['made', 6]),
            go(ill, ['better', 3]), go({ ...ill, step: 3 }, ['worse', 3]), go(ill, ['over', 3])])""")
        self.assertEqual(got, [None, {"does": "save", "n": 3, "at": "day"}, None, [1, 0, 3], [2, 0, 4], [3, 0, 6], [2, 1, 5], [1, 0, 6], None, [2, 1, 6], None, [3, 0, 3], None])

    def test_nights_and_what_eases_by_itself(self):
        got = ask(CORE + """const thing = { ebb: { at: 'long', by: 1 }, steps: [{ says: 'a' }, { says: 'b' }, { says: 'c' }] };
          const ill = { thing, step: 3, good: 0, day: 1, at: 't2' }; const now = (...nights) => ({ day: 1, nights });
          const slow = { ...ill, thing: { ...thing, ebb: undefined, save: { ability: 'con', dc: 9 }, every: 'long', passes: 1, worse: false } };
          const one = A.after(slow, 'failed', now('t3', 't1', 't4'));
          say([A.dueOf(ill, now('t1', 't2')), A.dueOf(ill, now('t1', 't3', 't4')), A.after(ill, 'ebb', now('t3', 't4')), A.after(ill, 'ebb', now('t3', 't4', 't5')), one.at, one.step, A.dueOf(one, now('t3', 't4')).n])""")
        self.assertIsNone(got[0])
        self.assertEqual(got[1], {"does": "ebb", "n": 2, "at": "long"})
        self.assertEqual((got[2]["step"], got[2]["at"], got[3]), (1, "t4", None))
        self.assertEqual(got[4:], ["t3", 3, 1])

    def test_cups_and_doses(self):
        got = ask(CORE + """const by = Object.fromEntries((await read('afflictions.json')).things.map((t) => [t.id, t]));
          const start = (id) => ({ thing: by[id], step: 0, good: 0, day: 1, at: '' }); const on = (day, ...nights) => ({ day, nights });
          let d = A.after(start('drink'), 'press', on(1)); const asked = A.dueOf(d, on(1)); const kept = A.after(d, 'made', on(1)); d = A.after(d, 'failed', on(1));
          let m = start('many-doses'); const due = []; for (const day of [1, 1, 1, 2, 2, 2, 2]) { m = A.after(m, 'press', on(day), { free: 2 }); due.push(Boolean(A.dueOf(m, on(day)))); if (due.at(-1)) m = A.after(m, 'made', on(day)); }
          say([asked.does, [kept.step, A.dueOf(kept, on(1))], [d.step, A.dueOf(d, on(1))], A.after(d, 'ebb', on(2, 't1')), due])""")
        self.assertEqual(got, ["save", [0, None], [1, None], None, [False, False, True, False, False, True, True]])

    def test_the_sheet_is_the_truth(self):
        got = ask(CORE + """const thing = { name: 'Grey fever', steps: [{ says: 'a', quiet: true }, { says: 'b' }] }; const e = (id, more) => ({ id, key: 'own:grey fever', ...more });
          const at = (step, effects, more = {}) => A.owes({ thing: { ...thing, ...more.thing }, step, act: 'x', laid: more.laid }, { effects });
          say([at(1, []), at(1, [e('old')]), at(2, []).lay.own, at(2, [e('x-0')]), at(2, [e('old'), e('x')]), at(0, [e('x')]), at(2, [e('x', { over: {} })]).off, at(2, [], { thing: { time: { minutes: 1 } }, laid: true }),
            A.ranOut({ thing: { ...thing, time: { minutes: 1 } }, step: 2, laid: true }, { effects: [] })])""")
        self.assertEqual(got, [None, {"off": ["old"], "lay": None}, {"name": "Grey fever", "says": "b", "rules": [], "harm": True}, None, {"off": ["old"], "lay": None},
                               {"off": ["x"], "lay": None}, [], None, True])

    def test_the_form_there_and_back(self):
        got = ask(CORE + """const f = await read('afflictions.json'); const plain = f.things.filter((t) => !t.asks && !t.hit && !t.time && !t.ebb && !t.press);
          const bare = (t) => t.steps.map((s) => [s.says, Boolean(s.quiet), s.rules || []]);
          const same = plain.filter((t) => { const x = A.thingFrom(A.formOf(t, true)).thing; return JSON.stringify([bare(x), x.save, x.every]) !== JSON.stringify([bare(t), t.save, t.save && t.every]); }).map((t) => t.id);
          const form = (more) => ({ rule: 'diseases', name: 'X', says: '', cure: '', ability: 'con', dc: '12', every: 'day', passes: '2', steps: [{ says: 'a', does: 'slow' }, { says: ' ', does: '' }], ...more });
          say([same, plain.length > 8, A.thingFrom(form({ name: ' ' })).wrong, A.thingFrom(form({ dc: '0' })).wrong, A.thingFrom(form({ dc: 'x' })).wrong, A.thingFrom(form({ steps: [] })).wrong, A.thingFrom(form({ ability: '' })).thing.save ?? null, A.thingFrom(form()).thing.steps, A.DOES.map((d) => d.rules)])""")
        self.assertEqual(got[:7], [[], True, "Give it a name.", "The DC is a number from 1 to 30.", "The DC is a number from 1 to 30.", "Say at least one step.", None])
        self.assertEqual(got[7], [{"says": "a", "rules": [{"type": "speed_bonus", "value": -10}]}])
        for rules in got[8]:
            self.assertEqual(giving.own_effect({"name": "x", "rules": rules})["rules"], rules)

    def test_a_slot_or_a_hit_die_goes(self):
        got = ask(CORE + """const d = (more) => ({ spellcasting: { slots: [4, 2], ...more }, hitDice: { pools: [{ class: 'bard', die: 8, max: 3, left: 2 }, { class: 'wizard', die: 6, max: 1, left: 1 }] } });
          const at = (hero, how, more) => { const x = A.drainedOf(hero, d(more), how); return x && [x.what, x.hero.slotState, x.hero.pactUsed, x.hero.hitDice]; };
          say([at({ slotState: { 1: 1 } }), at({}, { which: 'low' }), at({ slotState: { 2: 2 } }), at({}, {}, { pact: { n: 2, lvl: 3, used: 1 } }), at({ slotState: { 1: 4, 2: 2 } }), at({ slotState: { 1: 4, 2: 2 } }, { die: false }),
            A.drainedOf({}, { hitDice: { pools: [] } })])""")
        self.assertEqual(got, [["level 2 spell slot", {"1": 1, "2": 1}, None, None], ["level 1 spell slot", {"1": 1}, None, None], ["level 1 spell slot", {"1": 1, "2": 2}, None, None],
                               ["level 3 pact spell slot", None, 2, None], ["Hit Die (d8)", {"1": 4, "2": 2}, None, {"remaining": 2, "spent": {"bard": 2}}], None, None])


class AtTheTable(Table):
    def lay(self, rules, **dm):
        got = self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 6, "set": rules, "own": []}}, token=self.dm)
        self.assertEqual(got.status // 100, 2, got.raw)
        if dm:
            self.keep("rules-dm", {"id": "c", **dm})

    def screen(self, tab="campaign"):
        dm = self.open("dm-screen", role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1280, "height": 900})
        dm.evaluate("(t) => { location.hash = `#dm-screen/${t}`; }", tab)
        dm.wait_for_selector("[data-keep='scr:fold:cling']")
        self.unfold(dm)
        return dm

    def unfold(self, dm):
        if dm.locator("[data-keep='scr:fold:cling']:not([open])").count():
            dm.click("[data-keep='scr:fold:cling'] > summary")

    def give(self, dm, thing, hero="kim"):
        dm.select_option("[data-keep='ill:hero']", hero)
        dm.select_option("[data-keep='ill:thing']", label=thing)
        dm.click("[data-keep='ill:give']")

    def day(self, n):
        self.assertEqual(self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "day": n}, token=self.dm).status // 100, 2)

    def on(self, hero="kim"):
        return [(e["name"], e["says"]) for e in self.disk("characters", hero).get("effects", []) if not e.get("over")]

    def ill(self):
        return [(x["thing"]["name"], x["step"]) for x in self.disk("rules-dm", "c").get("ill", [])]

    def push(self, dm, words, where="main"):
        dm.click(f"{where} .ill button:text-is('{words}')")

    def test_a_sickness_from_the_first_day_to_the_last(self):
        self.lay({"diseases": {"on": True}})
        dm = self.screen()
        self.give(dm, "Grey fever")
        self.shows(dm, "Shivers. Nobody else would notice.", "[data-keep='scr:fold:cling']")
        self.came(self.ill, [("Grey fever", 1)])
        self.assertEqual(self.on(), [], "the player is not told of the first step")
        for path in ("campaigns/c", "characters", "rules-dm", "events", "sync"):
            self.assertNotIn(b"Grey fever", self.get(f"/api/{path}", token=self.kim).raw, path)
        self.day(self.disk("campaigns", "c").get("day", 1) + 1)
        self.shows(dm, "A new day. Constitution save, DC 12.", ".desk-waits")
        self.assertEqual(dm.locator(".desk-waits [data-callit]").count(), 1)
        shoot(dm, "affliction-due")
        self.push(dm, "Failed it", ".desk-waits")
        self.came(self.on, [("Grey fever", "Hot and weak. Checks are 1 lower.")])
        self.until(dm, "() => !document.querySelector('.desk-waits .ill')")
        right = "() => { const x = document.querySelector('main .ill'); return x && !x.innerText.includes('Their sheet does not show it'); }"
        self.until(dm, right)
        shoot(dm, "affliction-fold")
        self.push(dm, "Worse")
        self.came(self.on, [("Grey fever", "Shaking with fever. Checks and saves are 2 lower.")])
        self.day(self.disk("campaigns", "c")["day"] + 2)
        self.shows(dm, "2 new days: one save for each.", ".desk-waits")
        self.push(dm, "Made it", ".desk-waits")
        self.shows(dm, "1 of 2 good saves in a row.", ".desk-waits")
        self.push(dm, "Made it", ".desk-waits")
        self.came(self.on, [("Grey fever", "Hot and weak. Checks are 1 lower.")])
        # The player takes it off by themselves: the DM is told, and can put it right.
        effect = self.disk("characters", "kim")["effects"][0]["id"]
        self.assertEqual(self.post("/api/give", {"act": "act-off-0001", "do": "end", "on": {"hero": "kim"}, "effect": effect}, token=self.kim).status, 200)
        self.shows(dm, "Their sheet does not show it as it is now.", "main")
        dm.click("main .ill button:text-is('Put it right')")
        self.came(self.on, [("Grey fever", "Hot and weak. Checks are 1 lower.")])
        self.until(dm, right)
        self.push(dm, "It is over")
        self.came(self.on, [])
        self.assertEqual(self.ill(), [])
        self.assertEqual(dm.crashed, [])

    def test_cups_until_somebody_sleeps(self):
        self.lay({"drink": {"on": True}, "too-much-remedy": {"on": True, "settings": {"doses": 1, "dc": 17}}})
        dm = self.screen()
        self.give(dm, "Drink")
        for _ in range(2):
            self.push(dm, "One more cup")
            self.shows(dm, "Constitution save, DC 10.", ".desk-waits")
            self.push(dm, "Failed it", ".desk-waits")
            self.until(dm, "() => !document.querySelector('.desk-waits .ill')")
        self.came(self.on, [("Drink", "Drunk. Checks and attack rolls are 2 lower.")])
        self.give(dm, "Too many doses", "ann")
        self.push(dm, "One more dose")
        self.shows(dm, "1 time today.", "main")
        self.push(dm, "One more dose")
        self.shows(dm, "Constitution save, DC 17.", ".desk-waits")
        self.push(dm, "It is over", ".desk-waits")
        self.came(self.ill, [("Drink", 2)])
        self.assertEqual(self.post("/api/events", {"id": "sleep", "type": "rest_long", "characterId": "kim", "campaignId": "c", "payload": {}}, token=self.kim).status, 200)
        self.shows(dm, "They slept: it is over", ".desk-waits")
        self.push(dm, "They slept: it is over", ".desk-waits")
        self.came(self.on, [])
        self.assertEqual(dm.crashed, [])

    def test_harm_that_drains(self):
        self.lay({"draining": {"on": True}, "slots-drained": {"on": True, "settings": {"which": "low", "die": True}}})
        dm = self.screen()
        most = "async (id) => { const s = await import('/core/store.js'); return (await import('/core/derive.js')).derive(s.getState().characters.find((c) => c.id === id), s.sources()).hp.max; }"
        was = dm.evaluate(most, "kim")
        self.give(dm, "Drained life")
        self.came(lambda: dm.evaluate(most, "kim"), was - max(1, was // 4))
        self.push(dm, "Worse")
        self.came(lambda: dm.evaluate(most, "kim"), was - was // 2)
        self.push(dm, "Better")
        self.came(lambda: dm.evaluate(most, "kim"), was - max(1, was // 4))
        dm.select_option("[data-keep='ill:thing']", label="A weakened score")
        dm.select_option("[data-keep='ill:ability']", "dex")
        dm.click("[data-keep='ill:give']")
        self.came(lambda: self.on()[-1:], [("A weakened score", "Dexterity is weakened. Its checks have Disadvantage.")])
        dm.select_option("[data-keep='ill:thing']", label="Years taken")
        dm.fill("[data-keep='ill:number']", "x")
        dm.click("[data-keep='ill:give']")
        self.told(dm, "How many? A number from 1 to 999.")
        dm.click("[data-keep='ill:drain']")
        self.came(lambda: len(self.story("resource_spent")), 1)
        spent = self.story("resource_spent")[0]["payload"]["resource"]
        now = self.disk("characters", "kim")
        self.assertTrue((now.get("slotState") or {}).get("1") if "slot" in spent else sum(now["hitDice"]["spent"].values()), spent)
        self.assertEqual(dm.crashed, [])

    def test_a_coated_weapon_hits_a_foe(self):
        self.lay({"weapon-coating": {"on": True}})
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        dm.evaluate("() => { location.hash = '#dm-screen/talk'; }")
        dm.wait_for_selector("[data-keep='scr:fold:cling']")
        self.unfold(dm)
        self.give(dm, "Sleeping sap")
        self.came(lambda: [n for n, _ in self.on()], ["Sleeping sap"])
        dm.wait_for_selector("[data-keep^='ill:hit:']")
        dm.select_option("[data-keep^='ill:hit:']", index=next(i for i, t in enumerate(dm.locator("[data-keep^='ill:hit:'] option").all_inner_texts()) if "Goblin" in t))
        dm.click("[data-keep^='ill:land:']")
        self.came(self.on, [])
        self.came(self.ill, [])
        foes = dm.evaluate("async () => { const r = await import('/modes/dm/runner.js'); const g = r.state.combatants.find((c) => c.side === 'enemy'); return (r.lain(g) || []).map((e) => [e.name, e.rules]); }")
        self.assertEqual(foes, [["Sleeping sap", [{"type": "condition", "condition": "Poisoned"}]]])
        self.assertEqual(dm.crashed, [])

    def test_one_of_ones_own_and_a_rule_that_is_off(self):
        self.lay({"curses": {"on": True}})
        dm = self.open("dm-mechanics", role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1280, "height": 900})
        dm.click(".mech-tabs button:text-is('All rules')")
        dm.click(".mech-family > summary:has(.mech-name:text-is('Dying and healing'))")
        dm.click(".mech-row[data-rule='curses']")
        dm.click("button:text-is('Write one of your own')")
        dm.click("button:text-is('Keep it')")
        self.shows(dm, "Give it a name.", ".table-form")
        dm.fill("[data-keep='aff:name']", "SECRETCURSE")
        dm.select_option("[data-keep='aff:ability']", "")
        dm.fill("[data-keep='aff:says:0']", "A cold breath")
        dm.select_option("[data-keep='aff:does:0']", "slow")
        shoot(dm, "affliction-form")
        dm.click("button:text-is('Keep it')")
        self.came(lambda: [(t["name"], t.get("save"), t["steps"]) for t in (self.disk("rules-dm", "c") or {}).get("things", [])],
                  [("SECRETCURSE", None, [{"says": "A cold breath", "rules": [{"type": "speed_bonus", "value": -10}]}])])
        self.shows(dm, "SECRETCURSE", ".mech-side")
        for path in ("campaigns/c", "rules-dm", "events", "sync"):
            self.assertNotIn(b"SECRETCURSE", self.get(f"/api/{path}", token=self.kim).raw, path)
        dm = self.screen()
        self.give(dm, "SECRETCURSE")
        self.came(self.on, [("SECRETCURSE", "A cold breath")])
        self.assertEqual(dm.locator(".desk-waits .ill").count(), 0)
        self.lay({"curses": {"on": False}})
        dm.wait_for_selector("[data-keep='scr:fold:cling']", state="detached")
        self.assertEqual(self.ill(), [("SECRETCURSE", 1)], "what is off is hidden, and kept")
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
