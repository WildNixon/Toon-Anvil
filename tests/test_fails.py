"""What the DM is spared in a fight: a cast made just before it waits in it, who
stands near a Hobgoblin Captain is said once, and what a failed save cannot do or
has not done yet is on the desk.

The rules alone in node, then the DM's desk with phones on one real server.
"""
from __future__ import annotations

import json
import subprocess
import unittest

import tests.test_words as words
from tests._harness import table
from tests.test_asks import HOLD, RULES, SAYS, cast
from tests.test_items import NODE, ROOT
from tests.test_v37_fight import DM, FALLS, FIGHT, HIGH, KIM, LOW, Table, shoot

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

NEAR = "button[aria-label='Ogre: advantage within 10 feet of Hobgoblin Captain']"
LINES = """
const ask = { save: 'wis', dc: 13, half: false, damage: [], targets: 2, spellId: 'hold-person' };
const line = (id, more = {}, said = {}) => ({ id, type: 'spell_cast', characterId: 'kim', fightId: null, payload: { spell: 'Hold Person', ask, ...said }, ...more });
const fight = { fightId: 'f1', started: true, round: 1, turn: 0, asked: [], combatants: [], early: ['e1'] };
const ids = (x) => x.map((o) => o.id);
"""


@unittest.skipUnless(NODE, "node is not installed")
class TheRules(unittest.TestCase):
    def node(self, script):
        done = subprocess.run([NODE, "--input-type=module", "-e", RULES + LINES + script + SAYS, "--", str(ROOT)],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return json.loads(done.stdout)

    def test_a_cast_just_before_the_fight_waits_in_it(self):
        got = self.node("""
const all = [line('e1'), line('e2'), line('e3', { fightId: 'f0' }), line('e4', { fightId: 'f1' })];
out.open = f.openAsks(all, fight).map((x) => [x.id, x.early === true]);
out.other = ids(f.openAsks([line('e1', { fightId: 'f0' })], fight));
""")
        self.assertEqual(got, {"open": [["e1", True], ["e4", False]], "other": []})

    def test_heard_long_ago_it_does_not(self):
        got = self.node("""
const now = 50 * 60 * 1000; const min = 60 * 1000;
out.early = f.earlyOf(new Map([['old', now - 11 * min], ['before the page', 0], ['new', now - 2 * min]]), now);
out.most = f.earlyOf(new Map(Array.from({ length: 30 }, (_, i) => [`e${i}`, now])), now);
""")
        self.assertEqual(got["early"], ["new"])
        self.assertEqual((len(got["most"]), got["most"][-1]), (20, "e29"))

    def test_what_keeps_one_from_waiting(self):
        got = self.node("""
const { early, ...older } = fight;
out.older = ids(f.openAsks([line('e1')], older));
out.odd = ids(f.openAsks([line('e1')], { ...fight, early: 'e1' }));
out.back = ids(f.openAsks([line('e1', {}, { act: 'a-1' }), { id: 'j', type: 'journal', characterId: 'kim', payload: { back: 'a-1' } }], fight));
out.asked = ids(f.openAsks([line('e1')], { ...fight, asked: ['e1'] }));
""")
        self.assertEqual(got, {"older": [], "odd": [], "back": [], "asked": []})

    def test_what_is_paid_for_and_nobody_has(self):
        got = self.node("""
const all = [line('e1', {}, { act: 'a-1' }), line('e2', { fightId: 'f1' }, { act: 'a-2' }), line('e3', { fightId: 'f1' }, { act: 'a-3' }), line('e4', { fightId: 'f1' })];
const kim = { id: 'kim', toGive: [{ act: 'a-1' }, { act: 'a-2' }] };
const seen = { ...fight, asked: ['e1', 'e2', 'e3', 'e4'] };
out.owed = f.owedCasts(all, seen, [kim]);
out.waits = ids(f.owedCasts(all, { ...seen, asked: ['e2'] }, [kim]));
out.now = ids(f.owedCasts(all, { ...seen, call: { from: { event: 'e1' } } }, [kim]));
out.none = [f.owedCasts(all, seen, [{ id: 'kim' }]), f.owedCasts(all, seen, null), f.owedCasts(null, seen, [kim]), f.owedCasts(all, { ...seen, started: false }, [kim])];
""")
        self.assertEqual(got["owed"], [{"id": "e1", "characterId": "kim", "spell": "Hold Person"}, {"id": "e2", "characterId": "kim", "spell": "Hold Person"}])
        self.assertEqual((got["waits"], got["now"], got["none"]), (["e2"], ["e2"], [[], [], [], []]))

    def test_how_its_save_ended_goes_with_it(self):
        got = self.node("""
const all = ['e2', 'e3', 'e4', 'e5'].map((id) => line(id, { fightId: 'f1' }, { act: id }));
const kim = { id: 'kim', toGive: ['e2', 'e3', 'e4', 'e5'].map((act) => ({ act })) };
const foe = (id, name) => ({ id, name, kind: 'monster', side: 'enemy', hp: 9, hpMax: 9 });
const done = (id, name, pass) => ({ id, name, pass, hp: 9, temp: 0, amount: 0 });
let now = { ...fight, combatants: [foe('c1', 'Ogre'), foe('c2', 'Ghoul')], casts: { gone: { failed: [] } } };
const asks = (event, targets) => { now = { ...now, call: { id: 's', ability: 'wis', targets, answers: {}, from: { event, characterId: 'kim' } } }; };
const land = (...them) => { now = f.landCall(now, them, {}).fight; };
asks('e2', ['c1', 'c2']); land(done('c1', 'Ogre', false)); land(done('c2', 'Ghoul', false));     // in two presses
now.casts = f.putBy(now.casts, 'e2', ['Paralyzed'], [{ name: 'Ogre', puts: { got: ['Paralyzed'], never: [] } }, { name: 'Ghoul', puts: { got: [], never: ['Paralyzed'] } }]);
asks('e3', ['c1']); land(done('c1', 'Ogre', true));
asks('e4', ['c1']); land(done('c1', 'Ogre', false));
now.casts = { ...now.casts, e4: { ...now.casts.e4, away: true } };
now.asked = [...now.asked, 'e5'];
out.kept = Object.keys(now.casts);
out.owed = f.owedCasts(all, now, [kim]).map(({ id, ended }) => [id, ended || null]);
asks('e3', ['c1']); land(done('c1', 'Ogre', false)); out.over = now.casts.e3.failed;             // a hero back in it, turned over
""")
        self.assertEqual(got["kept"], ["e2", "e3", "e4"])
        self.assertEqual(got["owed"], [
            ["e2", {"failed": ["Ogre", "Ghoul"], "names": ["Paralyzed"], "has": ["Ogre"], "never": ["Ghoul"]}],
            ["e3", {"failed": []}], ["e5", None]])
        self.assertEqual(got["over"], ["Ogre"])


class WhatAPhoneIsSent(unittest.TestCase):
    def test_of_a_failure_and_of_what_is_seen_to(self):
        fight = {**FIGHT, "early": ["e-1"], "asked": ["e-1"], "casts": {"e-1": {"failed": ["Dragon"]}}, "call": {**FIGHT["call"], "inAura": ["c2"], "puts": {"names": ["Paralyzed"], "ends": None}}}
        out = table.redact_encounter(fight, KIM)
        self.assertFalse({"puts", "inAura"} & set(out["call"]))
        self.assertNotIn("asked", out)
        self.assertNotIn("casts", out)                          # which foe failed is the DM's
        self.assertIn("casts", table.redact_encounter(fight, DM))


class TheDesk(Table):
    def setUp(self):
        super().setUp()
        self.n = 0

    def cast(self, spell="Hold Person", ask=HOLD, **more):
        self.n += 1
        ev = {**cast(f"e-{self.n}", spell, ask), **more}
        self.assertEqual(self.post("/api/events", ev, token=self.kim).status // 100, 2)
        return ev["id"]

    def heard(self, dm):
        """The desk has the line. With no fight nothing on it says so."""
        dm.evaluate("async () => { await (await import('/modes/dm/runner.js')).hearCasts(); }")

    # -- a cast before the fight -----------------------------------------

    def test_the_desk_says_before_the_fight(self):
        dm = self.desk()
        for ts in ("2026-01-01T00:00:00.000Z", "2099-01-01T00:00:00.000Z"):     # a phone's clock may say anything
            self.cast(ts=ts)
        self.cast("Light", None)                                # asks for nothing, so nothing is kept of it
        self.heard(dm)
        self.fight(dm, ("Ogre", 1))
        self.until(dm, "() => document.querySelectorAll('.cast-call').length === 2")
        self.shows(dm, "Kim Ironhand cast Hold Person before the fight: WIS save DC 13, 2 targets", ".cast-call")
        self.came(lambda: self.shared().get("early"), ["e-1", "e-2"])
        # One asked in the fight says nothing of before.
        self.cast(ask={**HOLD, "dc": 12, "targets": 1})
        self.until(dm, "() => [...document.querySelectorAll('.cast-call')].some((x) => x.innerText.includes('cast Hold Person: WIS save DC 12, 1 target'))")
        dm.locator(".cast-call button:text-is('Nothing to ask')").first.click()
        self.came(lambda: self.shared().get("asked"), ["e-1"])
        dm.reload()                                             # what the fight keeps, a reload keeps
        self.until(dm, "() => document.querySelectorAll('.cast-call').length === 2")
        self.assertEqual(dm.crashed, [])

    def test_what_was_seen_to_does_not_wait_in_the_next_fight(self):
        dm = self.desk()
        self.cast()
        self.heard(dm)
        self.fight(dm, ("Ogre", 1))
        self.shows(dm, "before the fight", ".cast-call")
        self.press(dm, "Nothing to ask")
        self.press(dm, "Clear")
        self.until(dm, "() => document.body.innerText.includes('No fight yet')")
        self.fight(dm, ("Ogre", 1))
        dm.wait_for_timeout(500)
        self.assertEqual(dm.locator(".cast-call").count(), 0)

    def test_one_taken_back_before_the_fight_does_not_wait(self):
        dm = self.desk()
        self.cast(payload={"spell": "Hold Person", "level": 2, "ask": HOLD, "act": "act-0001"})
        self.assertEqual(self.post("/api/events", {"id": "j-1", "type": "journal", "characterId": "kim", "ts": "2099-01-01T00:00:00.000Z",
                                                   "payload": {"text": "back", "back": "act-0001"}}, token=self.kim).status // 100, 2)
        self.heard(dm)
        self.press(dm, "Everyone")
        # At the very press, not once the next line of the Story came.
        got = dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); r.rollInitiative(); return r.castsWaiting().length; }""")
        self.assertEqual(got, 0)

    def test_a_page_opened_after_the_cast_keeps_none(self):
        self.cast()
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        dm.wait_for_timeout(500)
        self.assertEqual(dm.locator(".cast-call").count(), 0)
        self.assertNotIn("early", self.shared())

    def test_heard_while_the_dm_was_on_another_screen(self):
        """The ten minutes run from the cast, not from when the DM came back to the Stage."""
        dm = self.desk()
        dm.evaluate("() => { location.hash = '#dm-world'; }")
        dm.wait_for_selector("main [data-rendered='dm-world'] button:visible")
        early = self.cast()
        dm.wait_for_timeout(2500)
        self.cast("Fireball", {**HOLD, "spellId": "fireball"})
        dm.wait_for_timeout(2500)
        heard = dm.evaluate("async () => (await import('/modes/dm/runner.js')).heardCasts()")
        self.assertEqual([k for k, _ in heard], [early, "e-2"])
        self.assertGreater(heard[1][1] - heard[0][1], 1000)

    def test_heard_a_moment_after_start(self):
        """"I cast, roll Initiative": the server had it before the fight, the DM's page only after."""
        dm = self.desk()
        self.press(dm, "Everyone")
        self.foe(dm, "Ogre")
        dm.wait_for_timeout(1500)
        net = dm.context.new_cdp_session(dm)
        net.send("Network.enable")
        net.send("Network.emulateNetworkConditions", {"offline": False, "latency": 500, "downloadThroughput": -1, "uploadThroughput": -1})
        self.cast()
        dm.evaluate("() => [...document.querySelectorAll('button')].find((b) => b.innerText.trim() === 'Roll initiative & start').click()")
        self.shows(dm, "Kim Ironhand cast Hold Person before the fight", ".cast-call")
        self.came(lambda: self.shared().get("early"), ["e-1"])
        said = [json.loads(x) for x in (self.sandbox.data / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e.get("fightId") for e in said if e["type"] == "spell_cast"], [None])
        # Later on, one with no fight is an old one: the page had slept.
        dm.evaluate("""async () => { const now = Date.now; Date.now = () => now() + 61000;
          const r = await import('/modes/dm/runner.js'); await r.hearCasts(); }""")
        old = {**cast("e-old", "Hold Person", HOLD), "ts": "2025-01-01T00:00:00.000Z", "fightId": None}
        with (self.sandbox.data / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(old) + "\n")
        self.heard(dm)
        self.assertEqual(dm.evaluate("async () => (await import('/modes/dm/runner.js')).heardCasts().map(([id]) => id)"), ["e-1", "e-old"])
        self.assertEqual(self.lines(dm), 1)
        self.assertEqual(dm.crashed, [])

    def lines(self, dm):
        return dm.locator(".cast-call").count()

    def test_seen_to_in_one_window_it_does_not_wait_in_another(self):
        one, two = self.desk(), self.desk()
        two.evaluate("() => { location.hash = '#dm-world'; }")
        two.wait_for_selector("main [data-rendered='dm-world'] button:visible")
        self.cast()
        self.heard(one)
        self.heard(two)
        self.fight(one, ("Ogre", 1))
        self.press(one, "Nothing to ask")
        self.came(lambda: self.shared().get("asked"), ["e-1"])
        self.until(two, "async () => (await import('/modes/dm/runner.js')).heardCasts()[0][1] === 0")
        self.press(one, "Clear")
        self.came(lambda: (self.sandbox.data / "encounters/current.json").exists(), False)
        two.evaluate("() => { location.hash = '#dm-stage'; }")
        two.wait_for_selector("main [data-rendered='dm-stage'] button:visible")
        self.fight(two, ("Ogre", 1))
        two.wait_for_timeout(500)
        self.assertEqual(self.lines(two), 0)

    # -- who stands near the captain -------------------------------------

    def to(self, dm, who):
        for _ in range(9):
            if f"{who}'s turn" in dm.inner_text(".fight-now"):
                return
            self.press(dm, "Next turn")
            dm.wait_for_timeout(120)
        self.fail(f"{who} never came up")

    def test_said_once_it_holds_for_the_fight(self):
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Hobgoblin Captain", 1), ("Ogre", 1))
        self.press(dm, "Call for a save")
        dm.click("button[aria-label='Ogre is within 10 feet']")
        dm.click(".call-form button:text-is('Cancel')")
        self.press(dm, "Call for a save")
        self.assertEqual(dm.locator(".call-near [aria-pressed='true']").all_inner_texts(), ["Ogre"])
        dm.click(".call-form button:text-is('Cancel')")
        self.to(dm, "Ogre")
        self.assertEqual(dm.get_attribute(NEAR, "aria-pressed"), "true")
        shoot(dm, "near-the-captain", ".acts:visible")
        rolls = dm.locator("select[aria-label='How Ogre rolls']")
        self.assertIn("by the rules: advantage (Aura of Authority)", rolls.inner_text())
        # It moves away: one press, for its attacks and for the next save.
        dm.click(NEAR)
        self.assertEqual(dm.get_attribute(NEAR, "aria-pressed"), "false")
        self.assertNotIn("Aura", rolls.inner_text())
        self.press(dm, "Call for a save")
        self.assertEqual(dm.locator(".call-near [aria-pressed='true']").count(), 0)
        dm.click(".call-form button:text-is('Cancel')")
        # And back. Another window of the DM's has it from the fight, no phone hears of it,
        # and a captain who cannot act gives nothing.
        own = ("near", "edit", "updatedAt")
        said = lambda fight: {k: v for k, v in fight.items() if k not in own}                 # noqa: E731
        before = self.shared()
        dm.click(NEAR)
        self.came(lambda: list(self.shared().get("near") or {}), [next(c["id"] for c in before["combatants"] if c["name"] == "Ogre")])
        after = self.shared()
        self.assertEqual(said(after), said(before))
        self.assertNotIn("near", table.redact_encounter(after, KIM))
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          const c = r.state.combatants.find((x) => x.name === 'Hobgoblin Captain'); await r.addEffect(c.id, 'Stunned', null); r.publish(); }""")
        self.press(dm, "Next turn")
        self.to(dm, "Ogre")
        self.assertEqual(dm.locator(NEAR).count(), 0)
        self.assertNotIn("Aura", rolls.inner_text())
        self.assertEqual(dm.crashed, [])

    def test_near_one_captain_is_not_near_the_other(self):
        dm = self.desk()
        self.fight(dm, ("Hobgoblin Captain", 2), ("Ogre", 1))
        near = dm.locator(".acts-aim button[aria-pressed]:visible")
        self.to(dm, "Ogre")
        near.click()
        self.assertEqual((near.inner_text(), near.get_attribute("aria-pressed")),
                         ("Advantage within 10 feet of Hobgoblin Captain 1 or Hobgoblin Captain 2", "true"))
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          r.applyTo(r.state.combatants.find((x) => x.name === 'Hobgoblin Captain 1').id, -500); r.publish(); }""")
        self.press(dm, "Next turn")
        self.to(dm, "Ogre")
        self.assertEqual((near.inner_text(), near.get_attribute("aria-pressed")),
                         ("Advantage within 10 feet of Hobgoblin Captain 2", "false"))
        self.assertNotIn("Aura", dm.inner_text("select[aria-label='How Ogre rolls']"))
        near.click()                                            # beside the other one after all
        self.assertIn("Aura of Authority", dm.inner_text("select[aria-label='How Ogre rolls']"))
        self.assertEqual(dm.crashed, [])

    # -- a failed save ---------------------------------------------------

    def test_who_cannot_have_it_is_said_before_the_roll(self):
        self.keep("characters", {**self.disk("characters", "ann"), "effects": [
            {"id": "own-1", "name": "Stout heart", "rules": [{"type": "condition_immunity", "conditions": ["Charmed"]}], "from": {"name": "Ann"}}]})
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Ghoul", 1), ("Ogre", 1))
        self.press(dm, "Call for a save")
        dm.select_option("[data-keep^='call:cond:']", "Charmed")
        dm.click(".call-picks button:text-is('Everyone')")
        dm.click(".call-form button:text-is('Ask 4')")
        shoot(dm, "cannot-have-it", ".call-open")
        line = lambda who: dm.locator(f".call-open li:has-text('{who}')").inner_text()     # noqa: E731
        self.assertIn("cannot be Charmed", line("Ghoul"))
        self.assertIn("cannot be Charmed", line("Ann Ashdown"))
        for who in ("Ogre", "Kim Ironhand"):
            self.assertNotIn("cannot be", line(who))

    def owed(self, dm):
        """Kim has paid for Hold Person and has not said who has it."""
        self.fight(dm, ("Ogre", 1))
        self.keep("characters", {**self.disk("characters", "kim"), "toGive": [{"act": "act-0001", "name": "Hold Person", "spell": "hold-person", "level": 2}]})
        dm.reload()
        self.cast(payload={"spell": "Hold Person", "level": 2, "ask": HOLD, "act": "act-0001"})
        self.shows(dm, "Kim Ironhand cast Hold Person: WIS", ".cast-call")
        self.assertEqual(dm.locator(".cast-owed").count(), 0)

    def asked(self, dm, luck, put=None):
        dm.evaluate(FALLS, luck)
        self.press(dm, "Ask for the save")
        if put:
            dm.select_option("[data-keep^='call:cond:']", put)
        dm.click(".call-form button:text-is('Ask 1')")
        dm.locator(".call-open button.act:text-matches('^(Apply|Done)')").click()

    def test_the_desk_says_what_nobody_has_yet(self):
        dm = self.desk()
        self.owed(dm)
        self.press(dm, "Nothing to ask")
        self.shows(dm, "Kim Ironhand's Hold Person is paid for, and nobody has it yet. Their sheet has \"Give it\".", ".cast-owed")
        # The DM can put it away, and it stays away.
        self.press(dm, "Put it away", ".cast-owed")
        self.assertEqual(dm.locator(".cast-owed").count(), 0)
        self.came(lambda: self.shared().get("casts"), {"e-1": {"away": True}})
        dm.reload()
        self.shows(dm, "Kim Ironhand's turn", ".fight-now")
        dm.wait_for_timeout(500)
        self.assertEqual(dm.locator(".cast-owed").count(), 0)
        self.assertEqual(dm.crashed, [])

    def test_the_save_put_it_on_somebody(self):
        dm = self.desk()
        self.owed(dm)
        self.asked(dm, LOW, "Paralyzed")
        self.shows(dm, "Kim Ironhand's Hold Person: the save put Paralyzed on Ogre.", ".cast-owed")
        shoot(dm, "the-save-put-it-on", ".cast-owed")
        self.assertNotIn("nobody has it", dm.inner_text(".cast-owed"))
        self.came(lambda: self.shared().get("casts"), {"e-1": {"failed": ["Ogre"], "names": ["Paralyzed"], "has": ["Ogre"], "never": []}})
        dm.reload()
        self.shows(dm, "the save put Paralyzed on Ogre", ".cast-owed")
        self.assertEqual(dm.crashed, [])

    def test_nobody_failed(self):
        dm = self.desk()
        self.owed(dm)
        self.asked(dm, HIGH)
        self.shows(dm, "Nobody failed the save against Kim Ironhand's Hold Person: it is spent, and nobody has it.", ".cast-owed")
        self.assertNotIn("yet", dm.inner_text(".cast-owed"))

    def test_somebody_failed_and_has_nothing_yet(self):
        dm = self.desk()
        self.owed(dm)
        self.asked(dm, LOW)
        self.shows(dm, "Kim Ironhand's Hold Person is paid for, and nobody has it yet. Failed: Ogre. Their sheet has \"Give it\".", ".cast-owed")


if __name__ == "__main__":
    unittest.main()
