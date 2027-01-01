"""What a player does reaches the fight: a hit waits for the DM to say who it was
for, healing heals whoever it was for, and a failed save brings its condition.

Run: python3 -m unittest tests.test_v37_reach
"""
from __future__ import annotations

import json
import subprocess
import unittest

import tests.test_v37_crew as crew
import tests.test_v37_given as given
import tests.test_words as words
from tests import _phone_pack as pack
from tests._harness import ROOT, table
from tests.doors import hero_page, spell_card
from tests.test_scene_screens import FALLS       # the dice only: an id stays its own
from tests.test_items import NODE

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
Fight, LOW, APPLY = crew.Fight, crew.LOW, crew.APPLY


def node(script):
    out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class TheRules(unittest.TestCase):
    def test_which_hits_wait(self):
        got = node("""
          const { openHits } = await import('./app/core/fight.js');
          const now = Date.parse('2026-12-26T12:00:00Z');
          const ev = (id, payload, more = {}) => ({ id, type: 'attack', ts: '2026-12-26T11:59:00Z', characterId: 'ann', fightId: 'f', payload, ...more });
          const hit = { weapon: 'Longsword', total: 17, hit: null, crit: false, target: null, parts: [{ amount: 6, type: 'slashing' }, { amount: 2, type: 'slashing' }, { amount: 3, type: 'fire' }] };
          const dart = (n) => ({ total: null, crit: false, parts: [{ amount: n, type: 'force' }] });
          const cast = (id, more = {}) => ev(id, { spell: 'Magic Missile', hits: [dart(2), dart(5)], ...more }, { type: 'spell_cast' });
          const fight = { started: true, fightId: 'f', struck: ['seen', 'm:0'] };
          const open = (events, f = fight) => openHits(events, f, now);
          console.log(JSON.stringify({
            one: open([ev('a', hit)]).map((h) => [h.id, h.what, h.total, h.parts]),
            none: open([ev('seen', hit), ev('b', { ...hit, hit: false }), ev('c', { ...hit, target: 'Ogre' }), ev('d', hit, { fightId: 'other' }),
              ev('e', hit, { ts: '2026-12-26T11:00:00Z' }), ev('g', { ...hit, parts: [{ amount: 1e6, type: 'fire' }] }),
              ev('h', { ...hit, parts: [{ amount: 3, type: '<b>' }] }), ev('i', { ...hit, total: 'x' }), ev('j', null)]).length,
            before: open([ev('a', hit)], { ...fight, started: false }).length,
            darts: open([cast('m')]).map((h) => [h.id, h.total, h.parts[0].amount]),
            back: open([cast('n', { act: 'x' }), ev('z', { back: 'x' }, { type: 'journal' })]).length }));""")
        self.assertEqual(got["one"], [["a", "Longsword", 17, [{"amount": 8, "type": "slashing"}, {"amount": 3, "type": "fire"}]]])
        self.assertEqual((got["none"], got["before"], got["back"]), (0, 0, 0))
        self.assertEqual(got["darts"], [["m:1", None, 5]])

    def test_extra_dice_go_with_their_attack(self):
        got = node("""
          const { openHits } = await import('./app/core/fight.js');
          const now = Date.parse('2026-12-26T12:00:00Z');
          const at = (s) => `2026-12-26T11:59:${s}Z`;
          const blow = (id, s, more = {}) => ({ id, type: 'attack', ts: at(s), characterId: 'ann', fightId: 'f', payload: { weapon: 'Axe', total: 17, hit: null, parts: [{ amount: 6, type: 'slashing' }], ...more } });
          const extra = (rides, who = 'ann') => ({ id: 'x', type: 'spell_cast', ts: at('30'), characterId: who, fightId: 'f', payload: { spell: 'Ember', rides, hits: [{ total: null, crit: false, ifHit: true, parts: [{ amount: 5, type: 'fire' }] }] } });
          const open = (events, more = {}) => openHits(events, { started: true, fightId: 'f', struck: Object.keys(more), blows: more }, now)
            .map((h) => [h.id, h.ifHit || false, h.aim || null, (h.riders || []).map((r) => r.what)]);
          console.log(JSON.stringify({ both: open([blow('a', '20'), extra('a')]), missed: open([blow('a', '20'), extra('a')], { a: '' }), one: open([blow('a', '20', { hit: false }), extra('a')]),
            landed: open([blow('a', '20'), extra('a')], { a: 'ogre' }), other: open([blow('b', '10'), blow('a', '20'), extra('a')], { b: 'ogre', a: '' }),
            nobody: open([extra(undefined)]), stranger: open([blow('a', '20'), extra('a', 'bob')]) }));""")
        self.assertEqual(got, {"both": [["a", False, None, ["Ember"]]], "missed": [], "one": [], "landed": [["x:0", False, "ogre", []]],
                               "other": [["x:0", True, None, []]], "nobody": [["x:0", True, None, []]],
                               "stranger": [["a", False, None, []], ["x:0", True, None, []]]})

    def test_what_a_spell_that_needs_no_save_sends(self):
        got = node("""
          const { rollSpell } = await import('./app/core/spellcast.js');
          const d = { name: 'Ann', condition: null, features: [], critRange: 20 };
          const roll = (p) => rollSpell({ name: 'X', times: 1, note: '', ...p }, d);
          const auto = roll({ kind: 'auto', dice: '1d4+1', type: 'force', times: 3 });
          console.log(JSON.stringify([auto.hits.length, auto.hits.reduce((n, h) => n + h.parts[0].amount, 0) === auto.sum, auto.hits[0].total,
            roll({ kind: 'save', dice: '8d6', type: 'fire', save: 'dex', dc: 13 }).hits.length, roll({ kind: 'healing', dice: '2d8' }).hits.length]));""")
        self.assertEqual(got, [3, True, None, 0, 0])

    def test_every_condition_a_monsters_text_brings(self):
        got = node("""
          import { readFileSync } from 'node:fs';
          const { failureDoes, neverHas, readActions } = await import('./app/core/fight.js');
          const all = JSON.parse(readFileSync('app/data/compendium/monsters.json', 'utf8'));
          const list = Array.isArray(all) ? all : all.monsters || all.items;
          const puts = (who, what) => readActions(list.find((m) => m.name === who)).find((a) => a.name === what).puts;
          const read = list.flatMap((m) => readActions(m).filter((a) => a.puts));
          console.log(JSON.stringify({ n: read.length,
            cloaker: puts('Cloaker', 'Moan'), dretch: puts('Dretch', 'Fetid Cloud'), both: puts('Rakshasa', 'Baleful Command'),
            snake: puts('Constrictor Snake', 'Constrict'), minute: puts('Nalfeshnee', 'Horror Nimbus'),
            maybe: puts('Gladiator', 'Shield Bash'), nothing: failureDoes('_Failure:_ 9 (2d8) Fire damage.'),
            never: neverHas({ immunities: 'Poison; Exhaustion, _Poisoned_' }), plain: neverHas({ immunities: 'Fire' }) }));""")
        self.assertGreater(got.pop("n"), 60)
        turn = {"at": "end", "whose": "source", "turns": 1}
        self.assertEqual(got, {
            "cloaker": {"names": ["Frightened"], "ends": turn},
            "dretch": {"names": ["Poisoned"], "ends": {**turn, "whose": "self"}},
            "both": {"names": ["Frightened", "Incapacitated"], "ends": {**turn, "at": "start"}},
            "snake": {"names": ["Grappled"], "ends": None},
            "minute": {"names": ["Frightened"], "ends": {"at": "end", "whose": "self", "turns": 10}},
            "maybe": None, "nothing": None, "never": ["exhaustion", "poisoned"], "plain": []})


class TheDoor(given.Table):
    """The server's part of healing somebody else."""

    def heal(self, by, amount, *to, token=None, want=200, act=None, **more):
        self.n += 1
        return self.send("/api/give", {"act": act or f"heal-{self.n:08d}", "do": "heal", "by": by, "amount": amount, "to": list(to), **more},
                         token or self.seats.get(by), want)

    def hurt(self, hid, now, **more):
        self.change(hid, hp={"max": 28, "current": now, "temp": 0}, **more)

    def hp(self, hid):
        return self.disk("characters", hid)["hp"]["current"]

    def test_it_heals_up_to_the_maximum_and_wakes_the_dying(self):
        self.hurt("bob", 0, deathSaves={"successes": 1, "failures": 2})
        self.hurt("cid", 25)
        said = self.heal("ann", 9, {"hero": "bob", "max": 28}, {"hero": "cid", "max": 28}, name="Cure Wounds")
        self.assertEqual(said["healed"], [{"name": "Bob", "amount": 9}, {"name": "Cid", "amount": 3}])
        self.assertEqual((self.hp("bob"), self.hp("cid")), (9, 28))
        self.assertEqual(self.disk("characters", "bob")["deathSaves"], {"successes": 0, "failures": 0})
        rows = [json.loads(x) for x in given.serve.EVENT_LOG.read_text("utf-8").splitlines()]
        self.assertEqual([(e["characterId"], e["payload"]) for e in rows if e["type"] == "healed"], [
            ("bob", {"target": "Bob", "amount": 9, "with": "Cure Wounds", "from": "Ann"}),
            ("cid", {"target": "Cid", "amount": 3, "with": "Cure Wounds", "from": "Ann"})])

    def test_asked_again_it_heals_once(self):
        self.hurt("bob", 5)
        for _ in range(2):
            self.heal("ann", 6, {"hero": "bob", "max": 28}, act="heal-the-same-1")
        self.assertEqual(self.hp("bob"), 11)

    def test_who_may_not(self):
        self.hurt("bob", 5)
        bob = {"hero": "bob", "max": 28}
        self.heal("ann", 6, bob, token=self.seats["cid"], want=403)       # with somebody else's hero
        self.heal("ann", 6, {"hero": "eve"}, want=403)                    # not at this table
        for amount in (0, -5, 301, 2.5, True, "6", None):
            self.heal("ann", amount, bob, want=400)
        for to in ((), ("bob",)):
            self.heal("ann", 6, *to, want=400)
        self.fight()
        self.heal("ann", 6, {"row": "c9"}, want=404)
        self.assertEqual(self.hp("bob"), 5)

    def test_an_ally_with_no_sheet_and_never_a_foe(self):
        self.fight()
        rows = self.disk("encounters", "current")["combatants"]
        rows[0].update(side="ally", hp=2)
        rows[3].update(side="enemy", hp=2)
        self.fight(combatants=rows)
        self.assertEqual(self.heal("ann", 6, {"row": "c1"})["healed"], [{"name": "Goblin 1", "amount": 6}])
        self.assertEqual(self.disk("encounters", "current")["combatants"][0]["hp"], 8)
        self.heal("ann", 6, {"row": "c4"}, want=404)

    def test_a_hit_is_rolled_by_the_heros_own_player(self):
        hit = {"weapon": "Longsword", "total": 15, "parts": [{"amount": 5, "type": "slashing"}]}
        for who, want in (("ann", 200), ("bob", 400)):
            status, _ = self.call("POST", "/api/events", [{"type": "attack", "characterId": who, "payload": hit}], self.seats["ann"])
            self.assertEqual(status == 200, want == 200, who)

    def test_what_the_dm_has_seen_to_is_not_sent(self):
        out = table.redact_encounter({"id": "current", "started": True, "combatants": [], "struck": ["e-1"]}, {"id": "p", "role": "player", "characterIds": []})
        self.assertNotIn("struck", out)


class OnTheDesk(Fight):
    def phone(self, token, hid):
        page = self.open("sheet", token=token)
        hero_page(page, "attacks")
        page.wait_for_selector(".attack")
        return page

    def swing(self, page):
        """The first attack of the page: made ready, rolled, and then its damage."""
        n = len(self.story("attack_damage"))
        page.locator("main .attack").first.click()
        page.click(".action-sheet .f-main")
        page.locator(".rc-damage .act:text-is('Roll the damage')").last.click()
        self.came(lambda: len(self.story("attack_damage")), n + 1)

    def foe_hp(self, name="Ogre"):
        return next(c["hp"] for c in self.shared()["combatants"] if c["name"] == name)

    def test_a_players_hit_waits_and_lands_once_on_whoever_the_dm_says(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        was = self.foe_hp()
        ann = self.phone(self.ann, "ann")
        ann.evaluate(FALLS, 0.99)
        self.swing(ann)
        self.shows(dm, "a critical hit", ".hit-call")
        self.shows(dm, "Ann Ashdown", ".hit-call")
        self.assertEqual(self.foe_hp(), was, "nobody is hurt until the DM presses")
        amount = self.story("attack_damage")[-1]["payload"]["damage"]
        dm.dblclick(".hit-call button:has-text('Ogre')")
        self.came(self.foe_hp, was - amount)
        self.until(dm, "() => !document.querySelector('.hit-call')")
        dm.wait_for_timeout(400)
        self.assertEqual(self.foe_hp(), was - amount)
        # Hers, though it is Kim's turn.
        self.came(lambda: [(e["characterId"], e["payload"]["amount"]) for e in self.story("damage_dealt")], [("ann", amount)])
        dm = self.desk()
        dm.wait_for_selector(".fight-now")
        dm.wait_for_timeout(600)
        self.assertEqual(dm.locator(".hit-call").count(), 0, "another page of the DM does not ask again")

    def test_damage_that_rides_on_an_attack_waits_for_the_dm_to_say_it_hit(self):
        """A feature's dice, or its flat 5, are rolled apart from the attack they belong to."""
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        was = self.foe_hp()
        ann = self.phone(self.ann, "ann")
        send = """async () => {
          const { useAction } = await import('/core/heroacts.js');
          const { log } = await import('/core/events.js');
          const { getState } = await import('/core/store.js');
          const { character, derived } = getState();
          const a = { name: 'Ember Edge', text: 'When you hit with a melee attack, you deal 5 extra fire damage.',
            card: { when: 'hit', pays: [], rolls: [{ to: 'damage', dice: [], flat: '5', least: 0, type: 'fire' }] } };
          for (const ev of useAction(a, character, derived).events) await log(ev.type, ev.payload);
        }"""
        ann.evaluate(send)
        self.shows(dm, "only if the attack hit", ".hit-call")
        dm.dblclick(".hit-call button:has-text('Ogre')")
        self.shows(dm, "did the attack it goes with hit Ogre?", ".hit-call")
        dm.wait_for_timeout(500)
        self.assertEqual(self.foe_hp(), was)
        self.press(dm, "Missed", ".hit-call")
        self.until(dm, "() => !document.querySelector('.hit-call')")
        self.assertEqual((self.foe_hp(), self.story("damage_dealt")), (was, []))
        ann.evaluate(send)
        self.shows(dm, "only if the attack hit", ".hit-call")
        dm.click(".hit-call button:has-text('Ogre')")
        dm.wait_for_timeout(450)
        self.press(dm, "It hit", ".hit-call")
        self.came(self.foe_hp, was - 5)

    EMBER = """async () => {
      const { useAction } = await import('/core/heroacts.js');
      const { log } = await import('/core/events.js');
      const { getState } = await import('/core/store.js');
      const { character, derived } = getState();
      const a = { name: 'Ember Edge', text: 'When you hit with a melee attack, you deal 5 extra fire damage.',
        card: { when: 'hit', pays: [], rolls: [{ to: 'damage', dice: [], flat: '5', least: 0, type: 'fire' }] } };
      for (const ev of useAction(a, character, derived).events) await log(ev.type, ev.payload);
    }"""

    def test_one_press_for_an_attack_and_its_extra_dice(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        was = self.foe_hp()
        ann = self.phone(self.ann, "ann")
        ann.evaluate(FALLS, 0.9)
        # A slow line: the extra dice are pressed before the phone has heard that the attack is saved.
        ann.evaluate("() => { const real = window.fetch; window.fetch = async (u, o) => { const a = await real(u, o); if (o?.method === 'POST' && /events/.test(String(u))) await new Promise((r) => setTimeout(r, 1500)); return a; }; }")
        self.swing(ann)
        self.came(lambda: len(self.story("attack")), 1)
        ann.evaluate(self.EMBER)
        self.shows(dm, "and 5 fire with Ember Edge", ".hit-call")
        self.assertEqual(dm.locator(".hit-call").count(), 1)
        self.press(dm, "Missed", ".hit-call")
        self.until(dm, "() => !document.querySelector('.hit-call')")
        self.assertEqual((self.foe_hp(), self.story("damage_dealt")), (was, []))
        self.swing(ann)
        self.came(lambda: len(self.story("attack")), 2)
        ann.evaluate(self.EMBER)
        self.shows(dm, "and 5 fire with Ember Edge", ".hit-call")
        dm.dblclick(".hit-call button:has-text('Ogre')")
        self.came(self.foe_hp, was - 5 - self.story("attack_damage")[-1]["payload"]["damage"])
        self.until(dm, "() => !document.querySelector('.hit-call')")

    def test_a_foe_with_no_armor_class_is_asked_about(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); delete r.state.combatants.find((c) => c.name === 'Ogre').ac; await r.publish(); }""")
        was = self.foe_hp()
        ann = self.phone(self.ann, "ann")
        ann.evaluate(FALLS, 0.1)
        self.swing(ann)
        self.shows(dm, "Ogre", ".hit-call")
        dm.click(".hit-call button:has-text('Ogre')")
        self.shows(dm, "What is the Armor Class of Ogre?", ".hit-call")
        self.assertEqual(self.foe_hp(), was)
        dm.fill(".hit-call input", "19")
        dm.press(".hit-call input", "Enter")
        self.shows(dm, "misses Ogre, AC 19. No damage.", ".hit-call")
        self.came(lambda: next(c.get("ac") for c in self.shared()["combatants"] if c["name"] == "Ogre"), 19)
        self.assertEqual(self.foe_hp(), was)

    def test_a_roll_that_misses_hurts_nobody_until_the_dm_says_it_hits_after_all(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        was = self.foe_hp()
        ann = self.phone(self.ann, "ann")
        ann.evaluate(FALLS, 0.1)                 # a 3 on the die
        self.swing(ann)
        self.shows(dm, "Ogre misses", ".hit-call")
        swing, hurts = self.story("attack")[-1]["payload"], self.story("attack_damage")[-1]["payload"]["damage"]
        self.assertLess(swing["total"], 11)
        # Who it was for, even pressed twice, is no blow.
        dm.dblclick(".hit-call button:has-text('Ogre')")
        self.shows(dm, f"{swing['total']} to hit misses Ogre, AC 11. No damage.", ".hit-call")
        dm.wait_for_timeout(500)
        self.assertEqual((self.foe_hp(), self.story("damage_dealt")), (was, []))
        # It was for another: the names are back.
        self.press(dm, "Somebody else", ".hit-call")
        self.shows(dm, "Ogre misses", ".hit-call")
        dm.click(".hit-call button:has-text('Ogre')")
        dm.wait_for_timeout(450)
        self.press(dm, "It hits after all", ".hit-call")
        self.came(self.foe_hp, was - hurts)
        self.until(dm, "() => !document.querySelector('.hit-call')")
        # And one that is let go is seen to.
        self.swing(ann)
        dm.click(".hit-call button:has-text('Ogre')")
        dm.wait_for_timeout(450)
        self.press(dm, "Missed", ".hit-call.is-short")
        self.until(dm, "() => !document.querySelector('.hit-call')")
        self.came(lambda: len(self.shared()["struck"]), 2)
        self.assertEqual(self.foe_hp(), was - hurts)

    def test_the_dm_says_it_missed_before_there_is_any_damage(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        was = self.foe_hp()
        ann = self.phone(self.ann, "ann")
        ann.evaluate(FALLS, 0.1)                 # a 3 on the die
        ann.locator("main .attack").first.click()
        ann.click(".action-sheet .f-main")
        self.shows(dm, "misses Ogre, AC 11", ".hit-call.is-waiting")
        ann.click(".rc-damage .act:text-is('It missed')")
        self.until(dm, "() => !document.querySelector('.hit-call')")
        self.came(lambda: self.story("attack_damage")[-1]["payload"]["missed"], True)
        self.assertEqual((self.foe_hp(), self.story("damage_dealt")), (was, []))

    def test_a_hit_that_missed_and_many_at_once(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        was = self.foe_hp()
        ann = self.phone(self.ann, "ann")
        ann.evaluate(FALLS, 0.99)
        for n in range(1, 6):
            self.swing(ann)
            self.came(lambda: len(self.story("attack")), n)
        self.shows(dm, "Put all 5 hits away", "main")
        self.assertEqual(dm.locator(".hit-call").count(), 4)
        dm.locator(".hit-call button:text-is('Missed')").first.click()
        self.shows(dm, "Put all 4 hits away", "main")
        dm.click("button:has-text('Put all 4 hits away')")
        self.until(dm, "() => !document.querySelector('.hit-call')")
        self.came(lambda: len(self.shared()["struck"]), 5)
        self.assertEqual(self.foe_hp(), was)

    def test_the_darts_of_a_spell_land_one_by_one(self):
        self.keep("characters", {**self.disk("characters", "ann"), "classes": [{"class": "wizard", "subclass": None, "level": 1}],
                                 "spells": {"known": [], "prepared": ["magic-missile"]}})
        dm = self.dm_page = self.desk()
        self.fight(dm, ("Ogre", 2))
        ann = self.open("sheet", token=self.ann)
        Healing.cast(self, ann, "Magic Missile")
        self.until(dm, "() => document.querySelectorAll('.hit-call').length === 3")
        self.assertNotIn("to hit", dm.locator(".hit-call").first.inner_text(), "it never misses")
        one, two = (self.foe_hp(f"Ogre {n}") for n in (1, 2))
        for foe, left in (("Ogre 1", 2), ("Ogre 2", 1), ("Ogre 2", 0)):
            dm.locator(".hit-call").first.locator(f"button:has-text('{foe}')").click()
            self.until(dm, f"() => document.querySelectorAll('.hit-call').length === {left}")
        self.came(lambda: one + two - self.foe_hp("Ogre 1") - self.foe_hp("Ogre 2"),
                  sum(h["parts"][0]["amount"] for h in self.story("spell_cast")[0]["payload"]["hits"]))
        self.assertLess(self.foe_hp("Ogre 1"), one)

    def test_a_failed_save_brings_its_condition_and_its_end_and_says_who(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1), ("Skeleton", 1))
        dm.evaluate(LOW)
        self.press(dm, "Call for a save")
        self.press(dm, "Everyone", ".call-form")
        dm.fill("[data-keep^='call:dc']", "15")
        dm.select_option("[data-keep^='call:cond']", "Poisoned")
        dm.select_option("[data-keep^='call:ends']", label="end of their next turn")
        self.assertEqual(dm.input_value("[data-keep^='call:dc']"), "15", "what was typed is still there")
        dm.click(".call-form button:text-matches('^Ask')")
        self.shows(dm, "Poisoned on a failure", ".call-open")
        dm.click(".call-open li:has-text('Kim Ironhand') button:text-is('Failed')")
        dm.click(".call-open li:has-text('Ann Ashdown') button:text-is('Made it')")
        dm.click(APPLY)
        self.shows(dm, "Skeleton cannot be Poisoned", "body")
        self.came(lambda: (self.on("kim"), self.on("ann")), (["Poisoned"], []))
        self.came(lambda: sorted(t["name"] for t in self.shared()["timers"]), ["Poisoned", "Poisoned"])
        rows = {c["name"]: c["conditions"] for c in self.shared()["combatants"]}
        self.assertEqual((rows["Ogre"], rows["Skeleton"]), (["Poisoned"], []))
        for _ in range(5):                 # the rest of this round, and Kim's next turn to its end
            self.press(dm, "Next turn")
        self.came(lambda: self.on("kim"), [])

    def test_next_turn_while_a_save_is_on_its_way_to_the_sheets(self):
        """The end of what it gives is counted before the hero's row shows it. It is no leftover then."""
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        dm.evaluate(LOW)
        self.press(dm, "Call for a save")
        self.press(dm, "Everyone", ".call-form")
        dm.select_option("[data-keep^='call:cond']", "Poisoned")
        dm.select_option("[data-keep^='call:ends']", label="end of their next turn")
        dm.click(".call-form button:text-matches('^Ask')")
        dm.click(".call-open li:has-text('Kim Ironhand') button:text-is('Failed')")
        dm.click(".call-open li:has-text('Ann Ashdown') button:text-is('Made it')")
        # The answers come, and are held back until the test lets them go.
        dm.evaluate("""() => { const own = window.fetch; const held = new Promise((r) => { window.letGo = r; });
          window.fetch = async (...a) => { const answer = await own(...a); await held; return answer; }; }""")
        dm.click(APPLY)
        self.came(lambda: self.on("kim"), ["Poisoned"])
        dm.click("[data-keep='fight:next']")
        dm.evaluate("() => window.letGo()")
        self.came(lambda: "Poisoned" in [t["name"] for t in self.shared()["timers"]], True)
        turns = len(self.shared()["combatants"])
        for _ in range(2 * turns):
            dm.click("[data-keep='fight:next']")
        self.came(lambda: self.on("kim"), [])
        self.assertEqual(dm.crashed, [])

    def test_a_monsters_own_text_fills_the_condition_in(self):
        dm = self.dm_page
        self.fight(dm, ("Dretch", 1))
        self.more(dm, "Dretch").locator("button[aria-label='Fetid Cloud: ask for the save']").first.click()
        dm.wait_for_selector(".call-form")
        self.assertEqual(dm.input_value("[data-keep^='call:cond']"), "Poisoned")
        self.assertEqual(dm.evaluate("() => document.querySelector(\"[data-keep^='call:ends']\").selectedOptions[0].textContent"),
                         "end of their next turn")


class Healing(Fight):
    CLERIC = {"classes": [{"class": "cleric", "subclass": None, "level": 5}], "spells": {"known": [], "prepared": ["cure-wounds"]},
              "abilities": {"str": 10, "dex": 12, "con": 14, "int": 10, "wis": 16, "cha": 10}}

    def hurt(self, who, now, **more):
        rec = self.disk("characters", who)
        self.keep("characters", {**rec, **more, "hp": {**rec["hp"], "current": now}})

    def pick(self, page, name):
        page.locator(f".action-sheet .give-one:has-text('{name}') input").check()
        page.click(".action-sheet button:text-is('Heal')")

    def cast(self, page, name, level=None):
        hero_page(page, "spells")
        spell_card(page, name)
        if level:
            page.click(f".action-sheet .f-ways button:has-text('Level {level}')")
        page.click(".action-sheet .f-main")

    def test_a_spell_heals_who_it_was_for_out_of_a_fight(self):
        self.hurt("ann", 28, **self.CLERIC)
        self.hurt("kim", 4)
        ann = self.open("sheet", token=self.ann)
        self.cast(ann, "Cure Wounds", 1)
        self.shows(ann, "Kim Ironhand, 4 of", ".action-sheet")
        self.assertFalse(self.disk("characters", "ann").get("slotState"), "asked before it is paid for")
        self.pick(ann, "Kim Ironhand")
        self.came(lambda: self.hp("kim") > 4, True)
        self.shows(ann, "Kim Ironhand regains", "body")
        got = self.story("healed")
        self.assertEqual([(e["characterId"], e["payload"]["from"], e["payload"]["amount"]) for e in got], [("kim", "Ann Ashdown", self.hp("kim") - 4)])
        self.assertEqual(self.disk("characters", "ann")["slotState"]["1"], 1)

    def test_an_ally_with_no_sheet_is_healed_on_the_dms_own_screen(self):
        self.hurt("ann", 28, **self.CLERIC)
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1), ("Dretch", 1))
        self.more(dm, "Dretch").locator("button:text-is('foe')").first.click()
        self.line(dm, "Dretch").locator("input[type=number], input[inputmode=numeric]").first.fill("15")
        self.line(dm, "Dretch").locator("button:text-is('Hit')").click()
        row = lambda: next(c for c in self.shared()["combatants"] if c["name"] == "Dretch")  # noqa: E731
        self.came(lambda: (row()["side"], row()["hp"]), ("ally", 3))
        ann = self.open("sheet", token=self.ann)
        self.cast(ann, "Cure Wounds", 1)
        ann.wait_for_selector(".give-one:has-text('Dretch')")
        self.assertEqual(ann.locator(".give-one:has-text('Ogre')").count(), 0, "no foe is offered")
        self.pick(ann, "Dretch")
        self.came(lambda: row()["hp"] > 3, True)
        self.sees(self.line(dm, "Dretch").locator(".c-hp, .hp-now, button"), f"{row()['hp']}/18")
        self.press(dm, "Next turn")
        self.came(lambda: self.shared()["turn"], 1)
        self.assertGreater(row()["hp"], 3, "the DM's next save does not put it back")

    def test_called_off_it_costs_nothing(self):
        self.hurt("ann", 28, **self.CLERIC)
        ann = self.open("sheet", token=self.ann)
        self.cast(ann, "Cure Wounds", 1)
        ann.wait_for_selector(".give-who")
        ann.keyboard.press("Escape")
        ann.wait_for_timeout(400)
        self.assertEqual((self.story("spell_cast"), self.disk("characters", "ann").get("slotState") or {}), ([], {}))

    def test_a_potion_into_somebody_who_is_down_and_a_paladins_hands(self):
        self.hurt("ann", 10, classes=[{"class": "paladin", "subclass": None, "level": 3}],
                  inventory=[{"id": "p", "name": "Potion of Healing", "qty": 1, "kind": "potion"}])
        self.hurt("kim", 0, deathSaves={"successes": 0, "failures": 2})
        ann = self.open("sheet", token=self.ann)
        hero_page(ann, "features")
        ann.wait_for_selector(".lay-on-hands")
        ann.click(".lay-on-hands")
        ann.fill(".action-sheet input[type=number]", "4")
        self.pick(ann, "Kim Ironhand")
        self.came(lambda: self.hp("kim"), 4)
        self.came(lambda: self.disk("characters", "ann")["resourceState"], {"Lay On Hands": 11})
        self.assertEqual(self.disk("characters", "kim")["deathSaves"], {"successes": 0, "failures": 0})
        ann.click("#modes [data-place='pack']")
        pack.thing(ann, "Potion of Healing", "Give Potion of Healing to somebody to drink")
        self.pick(ann, "Kim Ironhand")
        self.came(lambda: self.hp("kim") >= 8, True)
        self.assertEqual((self.hp("ann"), self.disk("characters", "ann")["inventory"]), (10, []))


if __name__ == "__main__":
    unittest.main()
