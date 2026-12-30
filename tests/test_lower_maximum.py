"""What lowers the most hit points: it adds up, heals nobody when it ends, and a long rest gives it back."""
from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
import unittest

from tests._harness import ROOT
from tests.doors import hero_page
from tests.test_v37_given import Table, fighter
from tests.test_link import hero
from tests.test_trackers_played import Counts
from tests.test_v37_fight import setUpModule, tearDownModule  # noqa: F401
import giving


def bite(n, name="Grave bite", **more):
    return {"name": name, "rules": [{"type": "hp_less", "value": n}], "harm": True, **more}


class AtTheDoor(Table):
    def bitten(self, n, *to, time=None, name="Grave bite", by=None, **more):
        return self.give(by, None, *(to or ["bob"]), token=self.dm, own=bite(n, name), time={"rest": "long"} if time is None else time, **more)

    def hp(self, hid="bob"):
        hp = self.disk("characters", hid)["hp"]
        return hp["current"], hp["max"]

    def off(self):
        self.n += 1
        eid = next(e["id"] for e in self.disk("characters", "bob")["effects"] if not e.get("over"))
        self.send("/api/give", {"act": f"off-{self.n:08d}", "do": "end", "on": {"hero": "bob"}, "effect": eid}, self.dm)

    def test_it_takes_hit_points_along_and_gives_none_back(self):
        self.assertEqual(self.hp(), (28, 28))
        self.bitten(12)
        self.assertEqual(self.hp(), (16, 16))
        self.off()
        self.assertEqual(self.hp(), (16, 28))

    def test_two_bites_add_up_whoever_bit_and_the_later_end_stays(self):
        self.fight()
        self.bitten(5, time={})
        self.bitten(7, by="c1")
        self.assertEqual(self.hp(), (16, 16))
        on = [e for e in self.disk("characters", "bob")["effects"] if not e.get("over")]
        self.assertEqual([(e["rules"], e["time"]) for e in on], [([{"type": "hp_less", "value": 12}], {})])
        self.bitten(3, name="Cold breath")
        self.assertEqual(self.hp(), (13, 13), "another name is another harm")

    def test_bites_of_foes_nobody_has_met_add_up_and_name_nobody(self):
        self.fight(0, 0, started=False)
        self.bitten(5, by="c1")
        self.bitten(7, by="c4")
        self.assertEqual(self.bites(self.dm), [("Goblin 4", 12, True)], "the DM knows, and the sheet keeps it")
        self.told([("the DM", 12, False)], "Goblin")
        self.fight(1, 0, started=True)
        self.told([("Goblin 4", 12, False)])
        self.assertEqual(self.hp(), (16, 16))
        self.off()
        self.assertEqual(self.hp(), (16, 28))

    def bites(self, token):
        """(from whom, how many, is it marked as from a foe they have not met)"""
        status, rec = self.call("GET", "/api/characters/bob", token=token)
        self.assertEqual(status, 200)
        return [(e["from"]["name"], sum(r["value"] for r in e["rules"]), "unmet" in e) for e in rec["effects"] if not e.get("over")]

    def told(self, want, never=None):
        """What each player reads of Bob, and that no answer to them has the word."""
        for token in self.seats.values():
            self.assertEqual(self.bites(token), want)
            for path in ("/api/characters", "/api/characters/bob", "/api/events", "/api/changes?since=0") if never else ():
                self.assertNotIn(never, json.dumps(self.call("GET", path, token=token)[1]), path)

    def one_known_one_not(self, first):
        """Goblin 1 of a fight that was, and Zorg, who waits for the next one: who bites first, and who second."""
        ahead = {"started": False, "fightId": None, "combatants": [fighter(2, "ann"), fighter(3, "bob"), {**fighter(9), "name": "Zorg"}]}
        if first == "known":
            self.fight()
            self.bitten(5, by="c1")
        self.fight(0, 0, **ahead)
        self.bitten(7, by="c9")
        if first == "unmet":
            self.fight(0, 0, **{**ahead, "combatants": [fighter(1), *ahead["combatants"][:2]]})
            self.fight(1, 0, started=True, fightId="f-2")
            self.bitten(5, by="c1")

    def test_a_known_bite_and_one_of_a_foe_nobody_has_met(self):
        for first in ("known", "unmet"):
            with self.subTest(first=first):
                self.sandbox.write_record("characters", "bob", hero("bob", "Bob"))
                self.one_known_one_not(first)
                self.assertEqual(self.hp(), (16, 16))
                self.told([("Goblin 1", 12, False)], "Zorg")

    def test_the_hold_of_a_foe_nobody_has_met_is_not_told_either(self):
        """A made spell that lasts while its caster concentrates: whose hold it is names a row of the fight."""
        self.sandbox.write_record("custom-spells", "drain", {
            "id": "drain", "name": "Slow drain", "level": 1, "concentration": True,
            "how": {"lays": {"who": "foe", "rules": [{"type": "hp_less", "value": 4}], "time": {"minutes": 60}}}})
        cast = {"concentrating": "Slow drain"}
        self.fight(combatants=[fighter(1, concentrationId="k-1", **cast), fighter(2, "ann"), fighter(3, "bob")])
        self.give("c1", "spell:drain", "bob", token=self.dm)
        self.assertEqual(self.disk("characters", "bob")["effects"][0]["hold"]["by"], "c1")
        self.fight(0, 0, started=False, fightId=None, combatants=[
            fighter(1, concentrationId="k-1", **cast), fighter(2, "ann"), fighter(3, "bob"), fighter(9, concentrationId="k-9", **cast)])
        self.give("c9", "spell:drain", "bob", token=self.dm)
        one, = self.disk("characters", "bob")["effects"]
        self.assertEqual((one["from"]["name"], one["hold"]["by"], one["rules"][0]["value"]), ("Goblin 1", "c1", 8))
        self.told([("Goblin 1", 8, False)], "Goblin 9")
        self.told([("Goblin 1", 8, False)], '"c9"')

    def test_never_below_one(self):
        self.bitten(300)
        self.assertEqual(self.hp(), (1, 1))

    def test_a_bite_that_takes_more_than_there_is_gives_back_what_it_took(self):
        self.bitten(300)
        self.off()
        self.assertEqual(self.hp(), (1, 28))
        self.assertNotIn("under", self.disk("characters", "bob")["hp"], "and leaves nothing behind")

    def test_two_that_take_too_much_and_aid_on_top(self):
        self.bitten(20)
        self.bitten(20, name="Cold breath")
        self.assertEqual(self.hp(), (1, 1))
        self.give("ann", "aid", "bob")
        self.assertEqual(self.hp(), (1, 1), "Aid cannot lift them while 40 are gone of 33")
        self.off()
        self.assertEqual(self.hp(), (1, 13))
        self.off()
        self.assertEqual(self.hp(), (1, 33))
        self.off()                     # Aid is the last
        self.assertEqual(self.hp(), (1, 28))

    def test_two_of_one_name_that_take_too_much(self):
        self.bitten(20)
        self.bitten(20)
        self.off()
        self.assertEqual(self.hp(), (1, 28))

    def test_a_copy_without_a_bite_that_took_too_much(self):
        from tests._harness import table
        self.bitten(300)
        rec = self.disk("characters", "bob")
        table.without_effects(rec)
        self.assertEqual(rec["hp"], {"current": 1, "max": 28, "temp": 0})

    def test_beside_what_makes_it_higher(self):
        self.give("ann", "aid", "bob")
        self.assertEqual(self.hp(), (33, 33))
        self.bitten(10)
        self.assertEqual(self.hp(), (23, 23))
        self.off()                     # Aid was first in the list
        self.assertEqual(self.hp(), (18, 18))

    def test_a_turn_back_puts_it_on_again(self):
        self.fight(1, 1)
        self.bitten(8, time={"rounds": 1})
        self.fight(2, 1)
        self.assertEqual(self.hp(), (20, 28))
        self.fight(2, 0)
        self.assertEqual(self.hp(), (20, 20))

    def test_what_may_be_asked_and_by_whom(self):
        for n in (0, -3, 1000, "4", 2.5):
            self.give(None, None, "bob", token=self.dm, own=bite(n), want=400)
        self.give("ann", None, "bob", own=bite(4), want=403)
        self.assertEqual(self.hp(), (28, 28))

    def test_a_copy_without_effects_has_its_maximum(self):
        from tests._harness import table
        self.bitten(12)
        rec = self.disk("characters", "bob")
        table.without_effects(rec)
        self.assertEqual((rec["hp"]["current"], rec["hp"]["max"], rec["effects"]), (16, 28, []))


@unittest.skipUnless(shutil.which("node"), "needs node")
class WithoutAServer(unittest.TestCase):
    READ = """
      globalThis.fetch = async (u) => ({ ok: true, json: async () => JSON.parse(await (await import('node:fs')).promises.readFile(new URL(u), 'utf8')) });
      globalThis.location = { origin: '', hostname: 'localhost' };
      const app = process.argv[1]; const g = await import(app + '/core/giving.js');
      const text = await new Promise((r) => { let s = ''; process.stdin.on('data', (d) => { s += d; }).on('end', () => r(s)); });
      const say = (x) => process.stdout.write(JSON.stringify(x));
    """

    def ask(self, js, given=None):
        done = subprocess.run(["node", "--input-type=module", "-e", self.READ + js, (ROOT / "app").as_uri()], input=json.dumps(given),
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return json.loads(done.stdout)

    def test_two_hundred_stories_end_alike(self):
        rng, stories = random.Random(8), []
        for _ in range(200):
            f = {"fightId": "f", "started": True, "round": 1, "turn": 0, "combatants": [fighter(1), fighter(2, "ann"), fighter(3, "bob")]}
            some = [{"id": f"e{i}", "key": f"{kind}:{name}", "name": name, "says": "", "at": "", "day": 1, "time": rng.choice([{}, {"rest": "long"}, {"rounds": rng.randint(1, 3)}, {"minutes": 60}]),
                     "from": rng.choice([{"name": "the DM", "dm": True}, {"name": "Goblin", "row": "c1"}]),
                     **rng.choice([{}, {}, {"unmet": True, "from": {"name": "Zorg", "row": "c9"}}]), "level": rng.randint(1, 3), **rng.choice([{}, {"one": True}]),
                     "rules": rng.choice([[{"type": "hp_less", "value": rng.randint(1, 30)}], [{"type": "hp_less", "value": rng.randint(20, 300)}], [{"type": "hp_less", "value": 4}, {"type": "hp_max", "value": 9}],
                                          [{"type": "hp_max", "value": rng.randint(1, 9)}], [{"type": "ac_bonus", "value": -1}]])}
                    for i in range(rng.randint(1, 5)) for name in [rng.choice(["bite", "cold"])] for kind in [rng.choice(["own", "spell"])]]
            stories.append({"hp": {"max": 24, "current": rng.randint(0, 24)}, "some": some, "off": rng.choice(some)["id"],
                            "fights": [{**f, "round": rng.randint(1, 4), "turn": rng.randint(0, 2)} for _ in range(4)]})

        def told(st):
            now, out, was = {"id": "bob", "hp": st["hp"]}, [], None
            for e in st["some"]:
                now = giving.lay_on_hero(now, e, st["fights"][0])
                out.append(now)
            for f in st["fights"]:
                now = giving.settle_hero(now, f, {}.get, was, 1, True)[0] or now
                out.append(now)
                was = f
            return [*out, giving.without(now, lambda e: e["id"] == st["off"], was)[0], giving.without(now, lambda e: True, was)[0]]

        got = self.ask("""say(JSON.parse(text).map((st) => { let now = { id: 'bob', hp: st.hp }; const out = []; let was = null;
          for (const e of st.some) { now = g.layOnHero(now, e, st.fights[0]); out.push(now); }
          for (const f of st.fights) { now = g.settleHero(now, f, () => undefined, was, 1, true).hero || now; out.push(now); was = f; }
          return [...out, g.without(now, (e) => e.id === st.off, was).hero, g.without(now, () => true, was).hero]; }));""", stories)
        for i, (st, theirs) in enumerate(zip(stories, got)):
            self.assertEqual(told(st), theirs, f"story {i}")
            self.assertTrue(all(1 <= x["hp"]["current"] <= x["hp"]["max"] or x["hp"]["current"] <= 0 for x in theirs), f"story {i}")
            self.assertEqual(theirs[-1]["hp"], {"max": 24, "current": theirs[-1]["hp"]["current"]}, f"story {i}: with nothing on, all of it is back")

    def test_a_night_where_the_table_heals_slowly(self):
        """The maximum is whole again, and hit points are as the table's rule for a long rest has them."""
        got = self.ask("""const { derive } = await import(app + '/core/derive.js'); const { longRest } = await import(app + '/core/engine.js'); const src = { classes: [{ id: 'fighter', hitDie: 10 }] };
          const bitten = g.layOnHero({ id: 'k', classes: [{ class: 'fighter', level: 4 }], abilities: { con: 14 }, hp: { current: 36, max: 36 } }, { id: 'a', key: 'own:Bite', name: 'Bite', from: { name: 'the DM', dm: true }, time: { rest: 'long' }, rules: [{ type: 'hp_less', value: 12 }] }, null);
          const whole = g.without(bitten, (e) => e.id === 'a').hero; const night = (rest) => { const r = longRest(whole, derive(whole, src), { rest }); return [r.patch.hp.current, derive({ ...whole, ...r.patch }, src).hp.max]; };
          say([derive(bitten, src).hp.current, night({ hitPoints: 'none', hitDice: 'all' }), night({ hitPoints: 'all', hitDice: 'all' })])""")
        self.assertEqual(got, [24, [24, 36], [36, 36]])

    def test_what_follows_an_effect_is_as_unmet_as_the_effect_was(self):
        """After Haste from a foe nobody has met comes a turn of nothing, and it is from that foe too."""
        fight = {"fightId": "f", "started": True, "round": 1, "turn": 0, "combatants": [fighter(1), fighter(2, "bob")]}
        for more in ({"unmet": True}, {}):
            e = {"id": "e1", "key": "haste", "name": "Haste", "after": "haste-ends", "from": {"name": "Zorg", "row": "c1"}, "time": {"rounds": 3}, "rules": [], "at": "", "day": 1, **more}
            now = giving.lay_on_hero({"id": "bob", "hp": {"max": 24, "current": 24}}, e, fight)
            ours = giving.without(now, lambda x: True, fight)[0]
            theirs = self.ask("""const [h, fight] = JSON.parse(text); await g.catalogue(); say(g.without(h, () => true, fight).hero);""", [now, fight])
            self.assertEqual([x.get("unmet") for x in ours["effects"]], [more.get("unmet")])
            self.assertEqual(theirs, ours)

    SHEET = """const D = await import(app + '/core/derive.js'); const src = { classes: [{ id: 'fighter', hitDie: 10 }] };
          const bite = (id, n) => ({ id, key: 'own:' + id, name: id, from: { name: 'the DM', dm: true }, time: { rest: 'long' }, rules: [{ type: 'hp_less', value: n }] });
          const save = (h) => { const hp = D.hpInLine(h, D.derive(h, src).hp); return hp === h.hp ? h : { ...h, hp }; };       // as app.js does at every save
          const at = (h, level) => save({ ...h, classes: [{ class: 'fighter', level }] }); const off = (h, id) => g.without(h, (e) => e.id === id).hero;
          const bitten = (level, max, ...some) => some.reduce((h, [id, n]) => g.layOnHero(h, bite(id, n), null), at({ id: 'k', abilities: { con: 10 }, hp: { current: max, max } }, level));
    """

    def test_a_level_gained_while_a_bite_holds_the_maximum_at_one(self):
        """The part of a bite that was not taken goes by the hero as they are now, so that what is saved at its end is right."""
        got = self.ask(self.SHEET + """const one = at(bitten(1, 10, ['a', 40]), 3); const two = at(bitten(1, 10, ['a', 14], ['b', 18]), 3);
          say([one.hp, off(one, 'a').hp, two.hp, off(two, 'a').hp, save(off(two, 'a')).hp, save(off(off(two, 'a'), 'b')).hp])""")
        self.assertEqual(got, [{"current": 1, "max": 1, "under": 19}, {"current": 1, "max": 22}, {"current": 1, "max": 1, "under": 11},
                               {"current": 1, "max": 4}, {"current": 1, "max": 4}, {"current": 1, "max": 22}])

    def test_a_new_level_that_lifts_it_above_one_heals_nobody(self):
        got = self.ask(self.SHEET + """say([at(bitten(1, 10, ['a', 14]), 3).hp, at(bitten(1, 10, ['a', 4]), 3).hp, at(bitten(1, 10), 3).hp,
          at({ id: 'k', abilities: { con: 10 }, hp: { current: 1, max: 1 } }, 2).hp])""")
        self.assertEqual(got, [{"current": 1, "max": 8}, {"current": 18, "max": 18}, {"current": 22, "max": 22}, {"current": 16, "max": 16}],
                         "who was whole, with a bite that took less than there was, is whole after")

    def test_what_is_in_line_is_left_as_it_is(self):
        got = self.ask(self.SHEET + """const h = bitten(1, 10, ['a', 40]); const own = { ...at(h, 1), hp: { max: 1, current: 1, under: 9, override: 30 } };
          const kept = save(own); say([save(h) === h, save(kept) === kept, kept.hp, off(kept, 'a').hp])""")
        self.assertEqual(got, [True, True, {"max": 1, "current": 1, "under": 11, "override": 30}, {"max": 30, "current": 1, "override": 30}])

    def test_the_sheet_a_row_and_the_words(self):
        got = self.ask("""const { counted } = await import(app + '/core/laid.js'); const { derive } = await import(app + '/core/derive.js'); const { lowerWords } = await import(app + '/core/given.js');
          const e = (id, name, n, time = { rest: 'long' }) => ({ id, key: 'own:' + name, name, from: { name: 'the DM', dm: true }, time, rules: [{ type: 'hp_less', value: n }] });
          const h = (effects) => ({ id: 'k', classes: [{ class: 'fighter', level: 4 }], abilities: { con: 14 }, hp: { current: 99 }, effects }); const src = { classes: [{ id: 'fighter', hitDie: 10 }] };
          const max = (effects) => derive(h(effects), src).hp.max; const four = [e('a', 'Bite', 12), e('b', 'Cold', 7, {})];
          say([max([]), max(four), max([e('a', 'Bite', 500)]), derive(h(four), src).hp.current, lowerWords(four), counted({ hpMax: 9 }, four).less])""")
        self.assertEqual(got, [36, 17, 1, 17, ["Most hit points 12 lower: Bite. Until a long rest.", "Most hit points 7 lower: Cold. Until it is taken off."], 19])


class Played(Counts):
    def laid(self, page, *asks):
        return page.evaluate("""async (all) => { const { hand } = await import('/core/hand.js');
          for (const a of all) await hand({ act: 'act-' + Math.random().toString(36).slice(2, 12), do: 'give', to: [{ hero: 'kim' }], ...a }); }""", list(asks))

    def test_a_foe_without_a_sheet(self):
        page = self.mech()
        got = page.evaluate("""async () => { const { rowHp } = await import('/ui/components/effects.js');
          const e = (id, n, kind = 'hp_less') => ({ id, key: 'own:' + id, name: id, rules: [{ type: kind, value: n }] }); const c = { hp: 9, hpMax: 9 }; const out = [];
          for (const on of [[e('a', 4)], [e('a', 4)], [e('a', 4), e('b', 40)], [e('b', 40), e('c', 5, 'hp_max')], [e('c', 5, 'hp_max')], []]) { const moved = rowHp(c, on); out.push([moved, c.hp, c.hpMax]); }
          return [out, c.given]; }""")
        self.assertEqual(got, [[[True, 5, 5], [False, 5, 5], [True, 1, 1], [True, 1, 1], [True, 1, 14], [True, 1, 9]], {"more": 0, "temp": []}])

    def test_from_the_form_to_the_phone_and_over_a_night(self):
        self.keep("characters", hero("kim", "Kim Ironhand"))
        kim = self.phone()
        dm = self.screen()
        dm.evaluate("async () => { const fx = await import('/ui/components/effects.js'); fx.dmGive({ to: [{ hero: 'kim' }] }); }")
        dm.wait_for_selector(".give-form")
        self.assertFalse(dm.is_visible("text=Laid again under the same name"))
        dm.fill(".give-form label:has-text('Name') input", "Grave bite")
        self.assertEqual(dm.input_value(".give-long select"), "none")
        dm.fill(".give-form label:has-text('Most hit points lowered by') input", "12")
        self.assertEqual(dm.input_value(".give-long select"), "long")
        self.assertTrue(dm.is_visible("text=Laid again under the same name"))
        dm.click(".action-sheet button:text-is('Give it')")
        words = "Most hit points 12 lower: Grave bite. Until a long rest."
        self.shows(kim, "16/16", "body")
        hero_page(kim, "defences")
        self.shows(kim, words, "main")
        self.laid(dm, {"own": bite(3, "Cold breath"), "time": {}})
        self.shows(kim, "13/13", "body")
        kim.evaluate("() => { location.hash = '#now'; }")
        self.shows(kim, words, "body")
        kim.click("main button:text-is('Rest')")
        kim.click(".action-sheet button:text-is('Long rest')")
        self.shows(kim, "25/25", "body")
        self.came(lambda: [self.disk("characters", "kim")["hp"][k] for k in ("current", "max")], [25, 25])
        kim.wait_for_function("(w) => !document.body.innerText.includes(w)", arg=words)
        self.assertIn("Most hit points 3 lower: Cold breath. Until it is taken off.", re.sub(r"\s+", " ", kim.inner_text("body")))


if __name__ == "__main__":
    unittest.main()
