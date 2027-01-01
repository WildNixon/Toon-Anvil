"""The fight keeps the turn (3.7), in a browser: the DM's desk and two phones
on one real server.

A save asked of many reaches the phones and comes back; one press applies it.
A monster's actions are on its line. An effect ends when its turn comes, and
Back puts it on again. A boss gets its legendary actions back. A player is
told a turn early, can call a reaction, and never reads what a foe rolled.
"""
from __future__ import annotations

import json
import os
import unittest

import tests.test_link as link
import tests.test_words as words
from tests._harness import table
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

FALLS = """(x) => { Math.random = () => x; crypto.getRandomValues = (a) => a.fill(
    Math.floor(x * (2 ** (8 * a.BYTES_PER_ELEMENT) - 1))); }"""
LOW, MID, HIGH = 0.06, 0.52, 0.93      # a 2, an 11 and a 19 on the d20


def shoot(page, name, where=None):
    folder = os.environ.get("FIGHT_SHOTS")
    if not folder:
        return
    page.wait_for_timeout(250)
    if where:
        page.locator(where).first.scroll_into_view_if_needed()
    page.screenshot(path=f"{folder}/{name}.png", full_page=not where)


class Table(Screens):
    """The DM's desk and two phones."""

    def setUp(self):
        super().setUp()
        self.keep("characters", hero("ann", "Ann Ashdown"))
        self.host()
        self.kim, self.ann = self.seat("Kim", "kim"), self.seat("Ann", "ann")

    def desk(self):
        dm = self.open("dm-stage", role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1280, "height": 900})
        return dm

    def alone(self, *heroes):
        """The desk with no server behind it: these heroes are on this device only.
        While window.slow a save of Ann's sheet is under way, and after that it fails."""
        self.post("/api/table/close", {}, token=self.dm)
        page = self.page(role="dm", last="kim")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.add_init_script("localStorage.setItem('toonanvil.dataSource', 'local')")
        page.goto(f"{self.base}/#home")
        page.wait_for_selector("main [data-rendered] button:visible")
        self.assertEqual(page.evaluate("async (all) => { const { db } = await import('/core/db.js'); for (const h of all) await db.put('characters', h); return db.mode; }", list(heroes)), "local")
        page.goto(f"{self.base}/?again#dm-stage")
        page.wait_for_selector("main [data-rendered='dm-stage'] button:visible")
        page.set_viewport_size({"width": 1280, "height": 900})
        page.evaluate("""() => { window.said = []; new MutationObserver(() => {
          const t = document.querySelector('#toast'); if (t && !t.hidden) window.said.push(t.innerText.trim());
        }).observe(document.querySelector('#toast'), { childList: true, subtree: true, attributes: true, characterData: true });
        const put = IDBObjectStore.prototype.put;
        IDBObjectStore.prototype.put = function (rec, ...more) {
          if (!window.slow || rec?.id !== 'ann') return put.call(this, rec, ...more);
          window.out = true;
          const wait = () => { if (window.slow) this.get('ann').onsuccess = wait; else this.transaction.abort(); };
          wait();
          return this.get('ann');
        };
        window.hpOf = async (id) => (await (await import('/core/db.js')).db.get('characters', id)).hp.current; }""")
        return page

    def line(self, dm, who):
        """By the name in the line, which another line may hold as a target."""
        return dm.locator(f".combatant:has(.c-who > strong:text-matches('^{who}( |$)'))")

    def foe(self, dm, name, count=1):
        dm.fill("[data-keep='monster-count']", str(count))
        dm.fill("[data-keep='monster-search']", name)
        dm.click(f".builder-found button:has-text('{name} (CR')")

    def fight(self, dm, *foes, first=("Kim Ironhand", 40), then=("Ann Ashdown", 35)):
        """Everyone in, the foes added, and an order nobody has to guess: the
        two heroes by a typed number, the foes after them by their own roll."""
        self.press(dm, "Everyone")
        for name, count in foes:
            self.foe(dm, name, count)
        for who, n in (first, then):
            self.line(dm, who).locator(".c-init").click()
            dm.fill(".action-sheet input", str(n))
            self.press(dm, "OK", ".action-sheet")
        self.press(dm, "Roll initiative & start")
        self.shows(dm, f"{first[0]}'s turn", ".fight-now")
        # On the screen it has begun. On a slow machine it is saved a while later.
        self.came(lambda: (self.sandbox.data / "encounters/current.json").exists() and self.shared().get("started"), True)

    def more(self, dm, who):
        row = self.line(dm, who).first
        if row.locator(".c-more").get_attribute("hidden") is not None:
            row.locator("button:text-is('More')").click()
        return row

    def shared(self):
        return self.disk("encounters", "current")

    def sees(self, where, text):
        """As shows(), for a place only Playwright can find."""
        where.filter(has_text=text).first.wait_for(timeout=12000)


KIM = {"id": "p-kim", "role": "player", "characterIds": ["kim"]}
DM = {"id": "p-dm", "role": "dm", "characterIds": []}
FIGHT = {"id": "current", "started": True, "gone": [{"xp": 50}], "notes": {"lines": ["Fire Breath is back"]},
         "combatants": [
             {"id": "c1", "kind": "pc", "characterId": "kim", "name": "Kim", "hp": 20, "hpMax": 20, "reacted": True},
             {"id": "c2", "kind": "monster", "name": "Dragon", "hp": 200, "hpMax": 256, "reacted": True,
              "tell": "breathes in", "legendary": {"max": 3, "left": 1},
              "recharge": [{"name": "Fire Breath", "min": 5, "ready": False}]}],
         "timers": [{"id": "t1", "on": "c1", "name": "Bless", "at": "end", "whose": "c2", "turns": 1},
                    {"id": "t2", "on": "c2", "name": "Marked", "at": "never", "whose": "c2", "turns": 1}],
         "call": {"id": "s1", "ability": "dex", "dc": 18, "label": "Fire Breath", "showDc": False,
                  "damage": 63, "type": "fire", "half": True, "targets": ["c1", "c2"],
                  "answers": {"c1": {"total": 19, "nat": 14, "by": "player", "pass": True},
                              "c2": {"total": 9, "nat": 3, "by": "app", "pass": False}}}}


class WhatAPhoneIsSent(unittest.TestCase):
    """The server's part: what leaves for a player, and what a player may say."""

    def test_the_dm_is_sent_all_of_it(self):
        self.assertEqual(table.redact_encounter(FIGHT, DM), FIGHT)

    def test_a_player_is_not_sent_what_the_dm_keeps(self):
        out = table.redact_encounter(FIGHT, KIM)
        hero, foe = out["combatants"]
        for key in ("legendary", "recharge", "reacted"):
            self.assertNotIn(key, foe)
        self.assertEqual((foe["tell"], hero["reacted"]), ("breathes in", True))
        self.assertEqual([k for k in ("gone", "notes") if k in out], [])
        self.assertEqual([t["name"] for t in out["timers"]], ["Bless"])
        call = out["call"]
        self.assertEqual((call["ability"], call["label"], call["targets"]), ("dex", "Fire Breath", ["c1"]))
        self.assertEqual(call["answers"], {"c1": {"total": 19, "nat": 14, "by": "player"}})
        text = json.dumps(out)
        for secret in ('"dc"', "63", '"pass"', "Marked", "is back"):
            self.assertNotIn(secret, text)
        self.assertIn("dc", FIGHT["call"])                      # the DM's copy is not touched

    def test_a_dc_the_dm_says_aloud_is_sent(self):
        call = table.redact_encounter(dict(FIGHT, call=dict(FIGHT["call"], showDc=True)), KIM)["call"]
        self.assertEqual((call["dc"], call["answers"]["c1"]["pass"]), (18, True))
        self.assertNotIn("damage", call)
        self.assertNotIn("c2", call["answers"])

    def said(self, kind, payload, hero="kim"):
        return table.refuse_readers([{"type": kind, "characterId": hero, "payload": payload}], KIM)

    def test_a_player_answers_for_their_own_hero_only(self):
        good = {"call": "s1", "total": 14, "nat": 12, "by": "player", "who": "Kim"}
        self.assertIsNone(self.said("save_rolled", good))
        self.assertIsNone(self.said("save_rolled", {"call": "s1", "total": 21, "by": "hand"}))
        self.assertIsNone(self.said("reaction_called", {"who": "Kim", "round": 2}))
        self.assertIsNotNone(self.said("save_rolled", good, hero="ann"))
        self.assertIsNotNone(self.said("reaction_called", {"who": "Ann"}, hero="ann"))
        for bad in ({"total": 400}, {"total": "14"}, {"total": True}, {"total": 14.5}, {"nat": 21},
                    {"nat": 0}, {"by": "dm"}, {"by": "app"}, {"call": None}, {"who": "x" * 61}):
            with self.subTest(bad):
                self.assertIsNotNone(self.said("save_rolled", {**good, **bad}))
        self.assertIsNotNone(self.said("reaction_called", {"who": "Kim", "what": "y" * 61}))
        self.assertIsNotNone(self.said("save_rolled", "14"))


RULES = """async () => {
  const f = await import('/core/fight.js');
  const near = (a, b) => Math.abs(a - b) < 1e-9;
  const out = {};
  out.hit = [f.hitChance(5, 15).hit, f.hitChance(5, 15, { advantage: true }).hit,
    f.hitChance(5, 15, { disadvantage: true }).hit, f.hitChance(0, 40).hit, f.hitChance(30, 5).hit,
    f.hitChance(5, 15).crit].map((n) => Math.round(n * 10000) / 10000);
  out.save = [f.saveChance(2, 15), f.saveChance(-5, 30), f.saveChance(20, 5)];
  const s = f.spread('2d6+3');
  out.spread = [s.min, s.max, Math.round(s.mean * 1e6) / 1e6, Math.round(s.chances.get(10) * 36), Math.round(s.chances.get(5) * 36),
    near([...s.chances.values()].reduce((a, b) => a + b, 0), 1), f.spread('2d6+3', { crit: true }).max];
  // 55% to hit and 5% of those are crits: 2d6+3 means 10, the crit adds 7.
  out.usual = Math.round(f.usualDamage({ bonus: 5, parts: [{ dice: '2d6+3', type: 'slashing' }] }, 15) * 100) / 100;

  const rng = { die: () => 5 };
  const fight = { started: true, turn: 0, round: 1, timers: [], combatants: [
    { id: 'a', kind: 'pc', name: 'Kim', hp: 0, conditions: ['Prone'] },
    { id: 'b', kind: 'monster', name: 'Goblin', hp: 0 },
    { id: 'c', kind: 'monster', name: 'Dragon', hp: 90, reacted: true, legendary: { max: 3, left: 0 },
      recharge: [{ name: 'Fire Breath', min: 5, ready: false }] }] };
  f.addTimer(fight, { on: 'a', name: 'Prone', at: 'end', whose: 'a', cond: true });
  f.addTimer(fight, { on: 'a', name: 'Bless', at: 'start', whose: 'c', turns: 2 });
  out.next = f.nextUp(fight).name;
  const did = f.step(fight, { rng });
  out.step = [fight.turn, fight.round, did.ended.map((t) => t.name), fight.combatants[0].conditions,
    did.legendary, fight.combatants[2].legendary.left, did.recharged, 'reacted' in fight.combatants[2],
    fight.timers.map((t) => [t.name, t.turns]), f.stepLines(did, (id) => id)];
  f.stepBack(fight, did.undo);
  out.back = [fight.turn, fight.round, fight.combatants[0].conditions, fight.combatants[2].legendary.left,
    fight.combatants[2].recharge[0].ready, fight.combatants[2].reacted, fight.timers.map((t) => [t.name, t.turns])];
  f.step(fight, { rng });
  const round = f.step(fight, { rng });           // a hero at 0 still has a turn: death saves
  out.round = [fight.turn, fight.round, round.round];

  const list = [{ id: 'x', name: 'X', init: 12 }, { id: 'y', name: 'Y', init: 18 }, { id: 'z', name: 'Z', init: 12 }];
  out.order = [f.sortOrder(list).map((c) => c.id)];
  f.moveInOrder(list, 'z', -1);
  out.order.push(f.sortOrder(list).map((c) => c.id));

  const call = f.newCall({ ability: 'dex', dc: 15, targets: ['a', 'b', 'c', 'd'], damage: 21, half: true });
  f.answerCall(call, 'a', { total: 15, by: 'player' });
  out.second = f.answerCall(call, 'a', { total: 2, by: 'player' });
  f.rollCall(call, [{ id: 'b', kind: 'monster', conditions: ['Stunned'] }, { id: 'c', kind: 'monster' },
    { id: 'd', kind: 'pc' }], () => 2, { die: () => 4, d: () => 4, int: () => 4, next: () => 0.15 });
  out.call = [call.answers.a.pass, call.answers.b.pass, call.answers.c?.pass, f.callWaiting(call),
    f.callDamage(call, 'a'), f.callDamage(call, 'b'), f.callDamage(call, 'd')];
  f.decideCall(call, 'a', false);
  out.turned = [call.answers.a.total, f.callDamage(call, 'a')];
  out.words = [f.timerWords({ at: 'never' }, () => null), f.timerWords({ at: 'end', whose: 'a', turns: 1 }, () => null),
    f.timerWords({ at: 'start', whose: 'c', turns: 3 }, () => 'Dragon')];
  out.quick = f.QUICK_FOES.map((q) => [f.readActions(q).filter((a) => a.kind === 'attack').length > 0, q.ac > 9, q.hp > 0]);
  return out;
}"""


class Rules(Screens):
    """app/core/fight.js, asked in the browser that runs it."""

    def test_the_odds_the_loop_and_the_call(self):
        page = self.open("now")
        got = page.evaluate(RULES)
        self.assertEqual(got["hit"], [0.55, 0.7975, 0.3025, 0.05, 0.95, 0.05])
        self.assertEqual(got["save"], [0.4, 0, 1])
        self.assertEqual(got["spread"], [5, 15, 10, 6, 1, True, 27])
        self.assertEqual(got["usual"], 5.85)
        self.assertEqual(got["next"], "Dragon")                 # the dead goblin is passed over
        turn, rnd, ended, conds, legendary, left, recharged, reacted, timers, lines = got["step"]
        self.assertEqual((turn, rnd, ended, conds, legendary, left, reacted), (2, 1, ["Prone"], [], True, 3, False))
        self.assertEqual(recharged, [{"name": "Fire Breath", "roll": 5, "ready": True}])
        self.assertEqual(timers, [["Bless", 1]])
        self.assertEqual(lines, ["Prone ends on a", "Dragon has its legendary actions back",
                                 "Fire Breath is back (rolled 5)"])
        self.assertEqual(got["back"], [0, 1, ["Prone"], 0, False, True, [["Prone", 1], ["Bless", 2]]])
        self.assertEqual(got["round"], [0, 2, True])
        self.assertEqual(got["order"], [["y", "x", "z"], ["y", "z", "x"]])
        self.assertFalse(got["second"])
        passed_a, passed_b, passed_c, waiting, takes_a, takes_b, takes_d = got["call"]
        self.assertEqual((passed_a, passed_b, waiting, takes_a, takes_b, takes_d),
                         (True, False, ["d"], 10, 21, None))
        self.assertIn(passed_c, (True, False))
        self.assertEqual(got["turned"], [15, 21])
        self.assertEqual(got["words"], ["until removed", "until the end of their next turn",
                                        "for 3 more of Dragon's turns"])
        self.assertEqual(got["quick"], [[True, True, True]] * 6)


class TheSave(Table):
    def ask(self, dm, ability="Dex", dc="15", damage="28", who="Everyone", say=False):
        self.press(dm, "Call for a save")
        dm.click(f".call-form button.pick:text-is('{ability}')")
        dm.fill("[data-keep^='call:dc']", dc)
        dm.fill("[data-keep^='call:damage']", damage)
        if say:
            dm.check("[data-call='said']")
        dm.click(f".call-picks button:text-is('{who}')")
        dm.click(".call-form button:text-matches('^Ask ')")

    def test_asked_of_everyone_answered_on_the_phones_applied_by_one_press(self):
        dm = self.desk()
        dm.evaluate(FALLS, MID)                                  # every foe rolls an 11
        self.fight(dm, ("Goblin Warrior", 2))
        kim, ann = self.open("now", token=self.kim), self.open("table", token=self.ann)
        kim.evaluate(FALLS, LOW)                                 # Kim's own dice: a 2
        self.ask(dm)
        self.shows(kim, "Dexterity save", ".save-ask")
        self.shows(ann, "Dexterity save", ".save-ask")
        self.assertNotIn("DC", kim.inner_text(".save-ask"))
        self.assertNotIn("null", kim.inner_text(".save-ask"))
        shoot(kim, "save-asked", ".save-ask")
        # What Kim's phone was sent: no DC, no damage, no foe's answer.
        sent = kim.evaluate("""async () => (await (await fetch('/api/encounters/current',
          { headers: { 'X-Toon-Token': localStorage.getItem('toonanvil.token') } })).text())""")
        for secret in ('"dc"', '"damage"', '"pass"', '"legendary"'):
            self.assertNotIn(secret, sent)
        self.assertIn('"call"', sent)
        kim.click(".save-ask button:text-matches('^Roll it'):visible")
        ann.fill(".save-ask input:visible", "17")
        ann.click(".save-ask button:text-is('Send'):visible")
        self.shows(dm, "3, their phone: failed", ".call-open")
        self.shows(dm, "17, real dice: made it", ".call-open")
        self.shows(kim, "Dexterity save: 3", ".save-said")
        self.assertEqual(kim.locator(".save-ask").count(), 0)
        shoot(dm, "save-open", ".call-open")
        # The DM is the last word: Ann's 17 fails after all.
        dm.click(".call-open li:has-text('Ann Ashdown') button:text-is('Fails after all')")
        self.sees(dm.locator(".call-open li:has-text('Ann Ashdown')"), "takes 28")
        dm.click(".call-open li:has-text('Ann Ashdown') button:text-is('Makes it after all')")
        dm.click(".call-open button:text-matches('^Apply to 4')")
        self.came(lambda: self.disk("characters", "kim")["hp"]["current"], 0)
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"], 14)
        self.came(lambda: "call" in self.shared() and self.shared()["call"] is not None, False)
        self.came(lambda: dm.locator(".call-open").count(), 0)      # the disk has it before the screen does
        self.until(kim, "() => !document.querySelector('.save-ask, .save-said')")
        rolled = self.story("save_rolled")
        self.assertEqual(sorted((e["characterId"], e["payload"]["total"], e["payload"]["by"]) for e in rolled),
                         [("ann", 17, "hand"), ("kim", 3, "player")])
        self.assertEqual(dm.crashed + kim.crashed + ann.crashed, [])

    def test_a_dc_said_aloud_and_a_player_who_never_answers(self):
        dm = self.desk()
        dm.evaluate(FALLS, MID)
        self.fight(dm, ("Goblin Warrior", 1))
        kim = self.open("now", token=self.kim)
        self.ask(dm, ability="Con", dc="12", damage="", who="Every hero and ally", say=True)
        self.shows(kim, "Constitution save, DC 12", ".save-ask")
        # Nobody's phone answers: the DM says how it went, or rolls for them.
        dm.click(".call-open li:has-text('Kim Ironhand') button:text-is('Made it')")
        self.shows(kim, "made it", ".save-said")
        dm.click(".call-open li:has-text('Ann Ashdown') button:text-matches('^Roll')")
        self.sees(dm.locator(".call-open li:has-text('Ann Ashdown')"), "made it")   # 11 + 4
        dm.click(".call-open button:text-is('Done')")
        self.came(lambda: self.shared().get("call"), None)
        self.assertEqual(self.disk("characters", "kim")["hp"]["current"], 28)

    def test_a_save_on_the_phone_goes_by_the_sheets_rules(self):
        """Rage gives advantage on a Strength save, and nobody Paralyzed makes one."""
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "toggles": {"rage": "raging"},
                                 "classes": [{"class": "barbarian", "level": 3, "subclass": None}]})
        self.keep("characters", {**hero("ann", "Ann Ashdown"), "conditions": ["Paralyzed"]})
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        kim, ann = self.open("now", token=self.kim), self.open("table", token=self.ann)
        self.ask(dm, ability="Str", dc="12", damage="", who="Every hero and ally")
        self.shows(kim, "with advantage", ".save-ask")
        self.shows(ann, "By the rules this one fails: Paralyzed", ".save-ask")
        self.assertEqual(ann.locator(".save-ask button:text-matches('^Roll')").count(), 0)
        self.sees(dm.locator(".call-open li:has-text('Ann Ashdown')"), "cannot make this save")
        kim.click(".save-ask button:text-matches('^Roll it'):visible")
        self.came(lambda: [(e["payload"]["advantage"], len(e["payload"]["faces"])) for e in self.story("roll")], [(True, 2)])
        self.came(lambda: len(self.story("save_rolled")), 1)     # or it falls into the next test
        self.assertEqual(dm.crashed + kim.crashed + ann.crashed, [])

    def test_what_others_laid_on_them_counts(self):
        """Bless on a hero and Bane on a goblin, in the save and in the swing."""
        dm = self.desk()
        dm.evaluate(FALLS, MID)
        self.fight(dm, ("Goblin Warrior", 1))
        goblin = next(c for c in self.shared()["combatants"] if c["kind"] == "monster")
        die = {"type": "roll_die", "dice": "1d4", "on": "attack rolls and saving throws"}
        for n, (to, name, rules) in enumerate((({"hero": "kim"}, "Blessing", [die]),
                                               ({"row": goblin["id"]}, "Hex", [{**die, "less": True}, {"type": "ac_bonus", "value": 5}]))):
            got = self.post("/api/give", {"act": f"act-{n:08d}", "do": "give", "key": None, "by": None, "to": [to],
                                          "own": {"name": name, "rules": rules}, "time": {"rounds": 10}}, token=self.dm)
            self.assertEqual(got.status, 200, got)
        self.sees(self.line(dm, "Goblin Warrior"), f"AC {goblin['ac'] + 5}")
        kim = self.open("now", token=self.kim)
        kim.evaluate(FALLS, MID)
        self.ask(dm, damage="", who="Everyone")
        self.came(lambda: ((self.shared().get("call") or {}).get("answers") or {}).get(goblin["id"], {}).get("total"), 11 + 2 - 3)
        kim.click(".save-ask button:text-matches('^Roll it'):visible")
        self.came(lambda: [e["payload"]["total"] - e["payload"]["nat"] for e in self.story("save_rolled")], [self.dex() + 3])
        self.press(dm, "Drop it")
        for _ in range(2):
            self.press(dm, "Next turn")
        self.shows(dm, "Goblin Warrior's turn", ".fight-now")
        row = self.line(dm, "Goblin Warrior").first
        row.locator(".acts-list button").first.click()
        bonus = int(row.locator(".acts-list button").first.inner_text().split("+")[1].split()[0])
        self.sees(row.locator(".swing"), f"{11 + bonus - 3} to hit")
        # A step taken back leaves on them what others laid there.
        self.press(dm, "Back")
        self.came(lambda: [e["name"] for e in self.shared()["effects"][goblin["id"]] if not e.get("over")], ["Hex"])
        self.assertEqual(dm.crashed + kim.crashed, [])

    def dex(self):
        return (self.disk("characters", "kim")["abilities"]["dex"] - 10) // 2

    def test_news_that_comes_while_the_screen_is_read_again(self):
        """A blow draws a phone's screen again. What the DM did while it read
        was told to nobody, and a settled save stayed on the screen."""
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        for mode, who, token in (("now", "kim", self.kim), ("table", "ann", self.ann)):
            with self.subTest(mode):
                page = self.open(mode, token=token)
                self.ask(dm, damage="", who="Every hero and ally")
                page.wait_for_selector(".save-ask")
                page.wait_for_timeout(300)
                # News in the moment between two screens: the old one lets go.
                page.evaluate("""async (mode) => {
                  const live = await import('/core/live.js');
                  const old = document.querySelector(`main [data-rendered='${mode}']`);
                  window.gap = 0;
                  new MutationObserver(() => { if (!old.dataset.rendered && !window.gap) { window.gap = 1; live.wake('encounters'); } })
                    .observe(old, { attributes: true });
                }""", mode)
                held = []

                def hold(route):
                    if page.evaluate("() => window.gap") and not held:
                        held.append((route, route.fetch()))
                    else:
                        route.fallback()
                page.route("**/api/encounters/current", hold)
                self.keep("characters", {**self.disk("characters", who), "hp": {"max": 28, "current": 20, "temp": 0}})
                self.assertEqual(self.put(f"/api/characters/{who}", self.disk("characters", who), token=self.dm).status, 200)
                end = link.time.monotonic() + 10
                while not held and link.time.monotonic() < end:
                    page.wait_for_timeout(20)
                self.assertTrue(held, "the screen was not drawn again")
                self.press(dm, "Drop it")
                self.came(lambda: self.shared().get("call"), None)
                page.wait_for_timeout(500)
                for route, was in held:          # two can ask at once: every one is answered
                    route.fulfill(response=was)                  # the fight as it was
                self.until(page, "() => !document.querySelector('.save-ask')", timeout=5)
                self.assertEqual(page.crashed, [])

    def test_a_player_cannot_answer_for_somebody_else(self):
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        self.ask(dm)
        self.came(lambda: bool(self.shared().get("call")), True)
        call = self.shared()["call"]["id"]
        lie = {"type": "save_rolled", "characterId": "ann",
               "payload": {"call": call, "total": 30, "by": "hand", "who": "Ann Ashdown"}}
        self.assertEqual(self.post("/api/events", lie, token=self.kim).status, 403)
        encounter = self.shared()
        self.assertGreaterEqual(self.request("PUT", "/api/encounters/current", encounter, token=self.kim).status, 400)


class TheDesk(Table):
    def test_a_monsters_attack_from_its_own_line(self):
        dm = self.desk()
        dm.evaluate(FALLS, MID)
        self.fight(dm, ("Goblin Warrior", 1))
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        self.shows(dm, "Goblin Warrior's turn", ".fight-now")
        row = self.line(dm, "Goblin Warrior")
        row.locator("button:text-is('Choose a target')").click()
        dm.click(".action-sheet button:has-text('Kim Ironhand, AC 11')")
        self.shows(dm, "to hit, about", ".acts-list")
        shoot(dm, "acts", ".acts")
        row.locator(".acts-list button.ghost").first.click()
        self.shows(dm, "Kim Ironhand, AC 11: hits", ".swings")
        self.assertEqual(row.locator(".swing button:text-matches('^Apply')").count(), 0, "the roll first, and the damage when it is asked for")
        row.locator(".swing button:text-is('Roll the damage')").click()
        row.locator(".swing button:has-text('Apply 6 to Kim Ironhand')").click()
        self.shows(dm, "landed on Kim Ironhand", ".swings")
        self.came(lambda: self.disk("characters", "kim")["hp"]["current"], 22)
        hurt = 22
        self.assertEqual(row.locator(".swing button:text-matches('^Apply')").count(), 0)   # once
        # The roll is this screen's until the turn moves on.
        self.press(dm, "Next turn")
        self.came(lambda: dm.locator(".swing").count(), 0)      # the disk has it before the screen does
        self.assertEqual(self.disk("characters", "kim")["hp"]["current"], hurt)
        self.assertEqual(dm.crashed, [])

    def test_an_effect_ends_on_its_turn_and_back_puts_it_on_again(self):
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        kim = self.open("now", token=self.kim)
        row = self.more(dm, "Goblin Warrior")
        row.locator("[data-keep^='effect-name']").fill("Hunter's Mark")
        row.locator("[data-keep^='effect-ends']").select_option(label="end of their next turn")
        row.locator("button:text-is('Add effect')").click()
        self.shows(dm, "Hunter's Mark", ".combatant .c-effects")
        self.came(lambda: [t["name"] for t in self.shared().get("timers", [])], ["Hunter's Mark"])
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")                              # the goblin is up
        self.assertEqual(len(self.shared()["timers"]), 1)
        self.press(dm, "Next turn")                              # its turn ends, and the mark with it
        self.shows(dm, "Hunter's Mark ends on Goblin Warrior", ".turn-notes")
        self.came(lambda: self.shared().get("timers", []), [])
        self.assertEqual(self.shared()["round"], 2)
        self.press(dm, "Back")
        self.came(lambda: [t["name"] for t in self.shared().get("timers", [])], ["Hunter's Mark"])
        self.assertEqual((self.shared()["round"], self.shared()["turn"]), (1, 2))
        # One by hand.
        self.more(dm, "Goblin Warrior").locator(".effects-list button:text-is('End it')").click()
        self.came(lambda: self.shared().get("timers", []), [])
        self.assertEqual(dm.crashed + kim.crashed, [])

    def test_a_boss_gets_its_legendary_actions_back(self):
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)                                 # a 6 on the recharge
        self.fight(dm, ("Adult Red Dragon", 1))
        kim = self.open("now", token=self.kim)
        row = self.line(dm, "Adult Red Dragon")
        self.shows(dm, "Legendary actions", ".uses")
        row.locator(".uses button:text-is('Use one')").click()
        row.locator(".uses button:text-is('Use one')").click()
        self.came(lambda: self.shared()["combatants"][2]["legendary"], {"max": 3, "left": 1})
        row.locator(".uses button.chip").click()                 # the breath is spent
        self.came(lambda: self.shared()["combatants"][2]["recharge"][0]["ready"], False)
        shoot(dm, "uses", ".uses")
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        self.shows(dm, "Adult Red Dragon has its legendary actions back", ".turn-notes")
        self.shows(dm, "Fire Breath is back", ".turn-notes")
        dragon = lambda: self.shared()["combatants"][2]          # noqa: E731
        self.came(lambda: (dragon()["legendary"]["left"], dragon()["recharge"][0]["ready"]), (3, True))
        self.assertNotIn("is back", kim.evaluate("""async () => (await (await fetch('/api/encounters/current',
          { headers: { 'X-Toon-Token': localStorage.getItem('toonanvil.token') } })).text())"""))

    def test_the_order_by_hand_a_tell_and_a_reaction_spent(self):
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        ann = self.open("table", token=self.ann)
        names = lambda: [c["name"] for c in self.shared()["combatants"]]      # noqa: E731
        self.assertEqual(names(), ["Kim Ironhand", "Ann Ashdown", "Goblin Warrior"])
        self.more(dm, "Goblin Warrior").locator("button:text-is('Earlier')").click()
        self.came(names, ["Kim Ironhand", "Goblin Warrior", "Ann Ashdown"])
        self.assertEqual(self.shared()["turn"], 0)               # it is still Kim's turn
        dm.reload()
        dm.wait_for_selector(".combatant")
        self.assertEqual(names(), ["Kim Ironhand", "Goblin Warrior", "Ann Ashdown"])
        row = self.more(dm, "Goblin Warrior")
        row.locator("button:text-is('Tell')").click()
        dm.fill(".action-sheet input, .action-sheet textarea", "raises its horn")
        self.press(dm, "OK", ".action-sheet")
        ann.click("button:has-text('To the fight')")            # where a phone reads the fight
        self.shows(ann, "Goblin Warrior: raises its horn", ".room-tell")
        self.more(dm, "Goblin Warrior").locator("button:text-is('Reaction used')").click()
        self.sees(self.line(dm, "Goblin Warrior"), "reaction used")
        self.came(lambda: self.shared()["combatants"][1].get("reacted"), True)
        self.press(dm, "Next turn")                              # its own turn: it is back
        self.came(lambda: self.shared()["combatants"][1].get("reacted"), None)

    def test_a_dead_foe_is_passed_over(self):
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 2))
        row = self.line(dm, "Goblin Warrior 1")
        row.locator("input[type='number']").first.fill("50")
        row.locator("button:text-is('Hit')").click()
        self.came(lambda: self.shared()["combatants"][2]["hp"], 0)
        self.sees(row, "\u221210")                              # the amount, off the bar
        self.assertEqual(row.locator(".hp-float.is-hurt").count(), 1)
        one, two = self.shared()["combatants"][2:]
        self.assertEqual((one["init"], one["group"]), (two["init"], two["group"]))   # one roll for the pack
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        self.shows(dm, "Goblin Warrior 2's turn", ".fight-now")
        self.press(dm, "Back")
        self.shows(dm, "Ann Ashdown's turn", ".fight-now")

    def test_a_quick_foe_and_dice_behind_the_screen(self):
        dm = self.desk()
        dm.evaluate(FALLS, MID)
        self.press(dm, "Everyone")
        dm.click("summary:text-is('Quick foe')")
        dm.click(".quick-foes button:has-text('Brute')")
        dm.click(".quick-foes button:has-text('Brute')")
        self.assertEqual(dm.locator(".combatant:has-text('Brute')").count(), 2)
        self.shows(dm, "XP", ".builder")
        before = len(self.story())
        dm.click("summary:text-is('Behind the screen')")
        dm.fill("[data-keep='behind:what']", "Stealth")
        dm.fill("[data-keep='behind:mod']", "6")
        dm.click(".behind button:text-is('d20')")
        self.shows(dm, "17 Stealth: d20 11 +6", ".behind-list")
        dm.wait_for_timeout(400)
        self.assertEqual(len(self.story()), before)              # no Story line, so no phone
        self.press(dm, "Roll initiative & start")
        # The button, and not the words under "Everything it can do".
        self.more(dm, "Brute").locator(".acts-list button:has-text('Multiattack')").click()
        self.came(lambda: dm.locator(".swing").count(), 2)
        self.assertEqual(dm.crashed, [])


class ThePhone(Table):
    def test_told_a_turn_early_and_what_is_left(self):
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        kim, ann = self.open("now", token=self.kim), self.open("now", token=self.ann)
        self.shows(ann, "You are next", ".f-top")
        self.shows(kim, "Your turn!", ".f-top")
        self.assertNotIn("next", kim.inner_text(".f-top"))
        self.assertEqual(kim.get_attribute(".left-bar", "aria-label"), "Used this turn")
        self.assertEqual(kim.locator(".left-bar button:visible").all_inner_texts(), ["Action", "Bonus", "Move", "Reaction"])
        kim.click(".left-bar button:text-is('Action')")
        self.until(kim, "() => document.querySelector('.left-bar button').getAttribute('aria-pressed') === 'true'")
        shoot(kim, "left", ".left-bar")
        shoot(ann, "on-deck", ".f-top")
        self.press(dm, "Next turn")
        self.until(ann, "() => !document.querySelector('.f-top').innerText.includes('next') && document.querySelector('.left-bar')")
        self.shows(kim, "Reaction!", ".react-bar")
        for _ in range(2):
            self.press(dm, "Next turn")
        # Kim again: a new turn, and all of it is back.
        self.until(kim, "() => document.querySelector('.left-bar button')?.getAttribute('aria-pressed') === 'false'")
        self.assertEqual(kim.crashed + ann.crashed, [])

    def test_i_react_reaches_the_dm(self):
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        ann = self.open("now", token=self.ann)
        ann.click(".react-bar button:text-is('Reaction!')")
        self.told(ann, "The DM has been told")
        self.shows(dm, "Ann Ashdown calls a reaction", ".react-call")
        shoot(dm, "react", ".react-call")
        self.press(dm, "They react", ".react-call")
        self.came(lambda: dm.locator(".react-call").count(), 0)      # the disk has it before the screen does
        self.came(lambda: self.shared()["combatants"][1].get("reacted"), True)
        self.sees(self.line(dm, "Ann Ashdown"), "reaction used")
        # Said once: a reload does not ask the DM again.
        self.assertEqual(len(self.story("reaction_called")), 1)
        self.press(dm, "Next turn")
        self.came(lambda: self.shared()["combatants"][1].get("reacted"), None)
        self.came(lambda: dm.locator(".react-call").count(), 0)      # the disk has it before the screen does

    def test_nothing_new_runs_off_a_small_phone(self):
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        kim, ann = self.open("now", token=self.kim), self.open("now", token=self.ann)
        for page in (kim, ann):
            page.set_viewport_size({"width": 360, "height": 740})
        self.press(dm, "Call for a save")
        dm.click(".call-form button.pick:text-is('Wis')")
        dm.click(".call-picks button:text-is('Everyone')")
        dm.click(".call-form button:text-matches('^Ask ')")
        for page, parts in ((kim, ".save-ask, .left-bar, .f-top"), (ann, ".save-ask, .react-bar, .f-top")):
            self.shows(page, "Wisdom save", ".save-ask")
            for part in parts.split(", "):
                self.assertGreater(page.locator(part).count(), 0, part)
            bad = page.evaluate("""(parts) => {
              const out = [];
              if (document.documentElement.scrollWidth > innerWidth) out.push('the page scrolls sideways');
              for (const n of document.querySelectorAll(parts)) {
                for (const b of n.querySelectorAll('button, input')) {
                  const r = b.getBoundingClientRect();
                  if (r.height < 44) out.push(`${b.textContent || b.placeholder} is ${Math.round(r.height)}px tall`);
                }
                for (const t of n.querySelectorAll('*')) {
                  if (t.childElementCount === 0 && t.textContent.trim() && parseFloat(getComputedStyle(t).fontSize) < 13) {
                    out.push(`${t.textContent} is under 13px`);
                  }
                }
              }
              return out;
            }""", parts)
            self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
