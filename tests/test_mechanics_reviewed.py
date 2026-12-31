"""What two reviewers found in the Mechanics page once it was built, each held by a test.

A rule that is secret still works; what waits is not lost; Undo, sets and files
leave nothing behind; and what the pages say is so.
"""
from __future__ import annotations

import json
import re
import unittest

from tests._harness import ROOT, table
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_mechanics import AtATable, Desk
from tests.test_mechanics_played import Played, RULES
from tests.test_rules_at_play import DICE, STRIKE
from tests.test_tablerules import NODE_DB
from tests.test_tablerules_secret import RULES as SHOWN, Ruled
from tests.test_v37_fight import MID, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)

# The shipped file of rules on the DM's own computer, with no table open. `camp` is an old campaign, `new` a new one.
MINE = NODE_DB + """
const kept = new Map([['toonanvil.role', 'dm']]);
globalThis.localStorage = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v), removeItem: (k) => kept.delete(k) };
const D = await import(app + 'core/ruledesk.js'); const C = await import(app + 'core/campaign.js');
await db.put('campaigns', { id: 'camp', name: 'Camp', active: true, day: 4 });
await db.put('campaigns', { id: 'new', name: 'New', day: 1, tableRules: { v: 1, seen: T.RULES_VERSION, set: {}, own: [] } });
await C.placeRules(await db.get('campaigns', 'camp'));
const say = (x) => console.log(JSON.stringify(x));
const at = async (id) => D.readDesk(await db.get('campaigns', id));
let desk = await at('camp');
const how = (d, id) => d.rules.get(id).state;
const fight = { started: true, fightId: 'f-1', round: 3 };
"""


@unittest.skipUnless(NODE, "needs node")
class WhatIsSecret(unittest.TestCase):
    def test_a_rule_the_dm_hides_still_plays_on_the_dms_screens(self):
        got = ask(MINE + """const is = () => { const r = S.getState().tableRules?.get('system-shock'); return r ? [r.state.on, r.state.settings.dc, r.secret] : null; };
          const out = [is()]; desk = await D.changeRule(desk, 'system-shock', { on: true, settings: { dc: 18 } }); out.push(is());
          desk = await D.hideRule(desk, 'system-shock'); out.push(is(), T.shownRules(S.getState().tableRules).length);
          desk = await D.changeRule(desk, 'system-shock', { settings: { dc: 12 } }); out.push(is());
          await C.placeRules(await db.get('campaigns', 'new')); out.push(is()); await C.placeRules(await db.get('campaigns', 'camp')); out.push(is());
          // Another screen of the DM's changed it.
          const d = structuredClone(await db.get('rules-dm', 'camp')); d.hidden.set['system-shock'].settings.dc = 9; await db.put('rules-dm', d);
          await C.heardOwnRules(); await C.placeRules(await db.get('campaigns', 'camp')); out.push(is());
          kept.set('toonanvil.role', 'player'); await C.placeRules(await db.get('campaigns', 'camp')); out.push(is()); say(out)""")
        self.assertEqual(got, [None, [True, 18, False], [True, 18, True], 0, [True, 12, True], [False, 15, False], [True, 12, True],
                               [True, 9, True], [False, 15, False]])

    def test_a_word_that_comes_while_it_is_being_read_is_not_lost(self):
        got = ask(MINE + """desk = await D.changeRule(desk, 'system-shock', { on: true }); desk = await D.hideRule(desk, 'system-shock');
          const d = structuredClone(await db.get('rules-dm', 'camp')); const c = await db.get('campaigns', 'camp'); const dc = () => S.getState().tableRules.get('system-shock').state.settings.dc;
          await C.heardOwnRules(); const one = C.placeRules(c); d.hidden.set['system-shock'].settings.dc = 9; await db.put('rules-dm', d); await C.heardOwnRules(); await one;
          const first = dc(); await C.placeRules(c); say([first, dc(), C.rulesMoved(c)])""")
        self.assertEqual(got, [9, 9, False])

    def test_no_rule_that_a_phone_carries_out_can_be_hidden(self):
        """Its id is named by a file that is not the DM's, or by what the sheet's Damage button calls."""
        app = ROOT / "app"
        text = "\n".join(p.read_text(encoding="utf-8") for p in app.rglob("*.js")
                         if not {"dm", "sim"} & set(p.relative_to(app).parts) and p.name not in ("ruledesk.js",))
        runner = (app / "modes/dm/runner.js").read_text(encoding="utf-8")
        strike = re.search(r"export function strikeHero\(.*?\n\}\n", runner, re.S).group(0)
        read = {i for i, r in RULES.items() if not r.get("waits") and re.search(rf"(?:settingsOf|isOn)\([^\n]*'{i}'", text + strike)}
        self.assertLessEqual({"instant-death", "dying", "rests", "critical-hits"}, read)
        self.assertEqual([i for i in sorted(read) if table.may_be_secret(RULES[i])], [])
        self.assertTrue(table.may_be_secret(RULES["system-shock"]))

    def test_a_secret_rule_of_the_app_comes_out_of_a_file_secret_or_not_at_all(self):
        got = ask(MINE + """desk = await D.changeRule(desk, 'system-shock', { on: true, settings: { dc: 18 } }); desk = await D.hideRule(desk, 'system-shock');
          const file = D.rulesFile(desk, { secret: true }); let two = await at('new'); const plan = D.filePlan(two, file);
          two = await D.takePlan(two, plan); const laid = [two.campaign.tableRules.set['system-shock'] ?? null, two.dm.hidden.set['system-shock'], T.shownRules(two.rules).map((r) => r.id)];
          const lines = (await db.queryEvents({})).filter((e) => e.campaignId === 'new' && e.payload.rule === 'system-shock').length;
          two = await D.undo(two); const back = [two.rules.get('system-shock').secret, how(two, 'system-shock').on, two.dm.hidden.set];
          // Shown here already, or one that no table can hide: it is not touched, and the plan says so.
          two = await D.changeRule(two, 'system-shock', { on: true }); const shown = D.filePlan(two, file);
          const odd = D.filePlan(two, { ...file, set: { flanking: { on: true, secret: true } } });
          say([plan.moves.map((m) => [m.id, m.secret]), laid, lines, back, shown.refused.map((r) => r.name), shown.moves.map((m) => m.id), odd.refused.map((r) => r.name), odd.moves.some((m) => m.id === 'flanking')])""")
        self.assertIn(["system-shock", True], got[0])
        self.assertEqual(got[1][:2], [None, {"on": True, "settings": {"dc": 18}}])
        self.assertNotIn("system-shock", got[1][2])
        self.assertEqual(got[2:4], [0, [False, False, {}]])
        self.assertEqual(got[4], ["System shock"])
        self.assertNotIn("system-shock", got[5])
        self.assertEqual(got[6:], [["Flanking"], False])


@unittest.skipUnless(NODE, "needs node")
class WhatWaits(unittest.TestCase):
    def test_an_old_campaign_knows_that_something_waits(self):
        got = ask(MINE + """const out = [S.getState().tableRules, C.rulesWait()];
          desk = await D.changeRule(desk, 'initiative', { settings: { rolls: 'sides' } }, { fight, after: true });
          out.push(S.getState().tableRules, C.rulesWait()); await D.rulesAfterFight(desk.campaign, null);
          out.push(C.rulesWait(), S.getState().tableRules.get('initiative').state.settings.rolls); say(out)""")
        self.assertEqual(got, [None, False, None, True, False, "sides"])

    def test_two_changes_of_one_rule_wait_together(self):
        got = ask(MINE + """const wait = () => desk.dm.wait?.dying?.to ?? null; const s = () => how(desk, 'dying').settings; const out = [];
          const later = async (settings) => { desk = await D.changeRule(desk, 'dying', { settings }, { fight, after: true }); return wait(); };
          out.push(await later({ dc: 12 }), await later({ exhaustion: 1 }), await later({ dc: 10 }), await later({ dc: 13 }));
          desk = await D.changeRule(desk, 'dying', { settings: { exhaustion: 2 } }, { fight }); out.push(wait(), s());
          desk = await D.applyWaiting(desk, null); out.push(s(), wait()); say(out)""")
        self.assertEqual(got[:4], [{"settings": {"dc": 12}}, {"settings": {"dc": 12, "exhaustion": 1}}, {"settings": {"exhaustion": 1}},
                                   {"settings": {"dc": 13, "exhaustion": 1}}])
        self.assertEqual(got[4:6], [{"settings": {"dc": 13}}, {"dc": 10, "keep": "healed", "exhaustion": 2}])
        self.assertEqual(got[6:], [{"dc": 13, "keep": "healed", "exhaustion": 2}, None])

    def test_what_waits_can_be_done_now(self):
        got = ask(MINE + """desk = await D.changeRule(desk, 'dying', { settings: { dc: 12 } }, { fight, after: true });
          desk = await D.changeRule(desk, 'dying', D.stateAfter(desk.rules.get('dying'), desk.rules.get('dying').waiting.to), { fight });
          say([how(desk, 'dying').settings.dc, desk.dm.wait])""")
        self.assertEqual(got, [12, {}])

    def test_a_set_says_how_a_waiting_rule_stands(self):
        got = ask(MINE + """desk = await at('new'); desk = await D.changeRule(desk, 'initiative', { settings: { rolls: 'sides' } }, { fight, after: true });
          const plan = D.setPlan(desk, desk.rules.sets.find((s) => s.id === 'book')); const out = [plan.moves.length, plan.drops.map((d) => d.name)];
          desk = await D.takePlan(desk, plan, { fight }); out.push(desk.dm.wait); desk = await D.applyWaiting(desk, null); out.push(how(desk, 'initiative').settings.rolls);
          // Beside other changes, the one Undo brings it back.
          desk = await D.changeRule(desk, 'initiative', { settings: { rolls: 'sides' } }, { fight, after: true });
          desk = await D.takePlan(desk, D.setPlan(desk, desk.rules.sets.find((s) => s.id === 'heroic')), { fight }); out.push(desk.dm.wait);
          desk = await D.undo(desk, { fight }); out.push(desk.dm.wait.initiative.to); say(out)""")
        self.assertEqual(got, [0, ["Initiative"], {}, "groups", {}, {"settings": {"rolls": "sides"}}])


@unittest.skipUnless(NODE, "needs node")
class NothingIsLeftBehind(unittest.TestCase):
    def test_undo_brings_the_offer_back(self):
        got = ask(MINE + """const is = () => { const r = desk.rules.get('instant-death'); return [r.state.on, r.differs, r.offer, T.shownRules(desk.rules).map((x) => x.id)]; };
          const out = [is()]; desk = await D.changeRule(desk, 'instant-death', { on: true }); out.push(is()); desk = await D.undo(desk); out.push(is());
          desk = await D.takePlan(desk, D.setPlan(desk, desk.rules.sets.find((s) => s.id === 'gritty'))); desk = await D.undo(desk); out.push(is().slice(0, 3)); say(out)""")
        before = [False, False, True, []]
        self.assertEqual(got, [before, [True, False, False, []], before, before[:3]])

    def test_a_set_saved_and_taken_changes_nothing(self):
        got = ask(MINE + """desk = await D.changeRule(desk, 'flanking', { on: true }); desk = await D.saveSet(desk, 'Mine');
          say([D.setPlan(desk, D.setsOf(desk).find((s) => s.mine)).moves.length, D.rulesFile(desk).set['instant-death'], D.filePlan(desk, D.rulesFile(desk)).moves.length])""")
        self.assertEqual(got, [0, {"on": False}, 0])

    def test_what_a_file_has_too_much_of_is_said(self):
        got = ask(MINE + """const own = Array.from({ length: 210 }, (_, i) => ({ id: `own-n${String(i).padStart(4, '0')}`, name: `Rule ${i}`, kind: 'words', says: 'x' }));
          const file = (n) => ({ format: 'toon-anvil-rules', version: 1, set: {}, own: own.slice(0, n) });
          say([D.filePlan(desk, file(210)).refused, D.filePlan(desk, file(210)).own.length, D.filePlan(desk, file(200)).refused])""")
        self.assertEqual(got, [[{"name": "10 more rules", "why": "a file can bring 200 at most"}], 200, []])


@unittest.skipUnless(NODE, "needs node")
class AtZero(unittest.TestCase):
    def test_kept_failures_count_only_while_the_table_keeps_them(self):
        got = ask(DICE + STRIKE + """const go = (keep, from, n, ds) => strikeHero(at(from, { deathSaves: ds }), { ...src, tableRules: lay({ dying: { settings: { keep } } }) }, n).hero.deathSaves;
          const had = { successes: 0, failures: 2, keep: 'long' };
          say([go('long', 5, -5, had), go('healed', 5, -5, had), go('healed', 0, -3, { ...had, failures: 1 }), go('healed', 0, 4, had),
            strikeHero(at(5, { deathSaves: had }), src, -5).hero.deathSaves])""")
        clean = {"successes": 0, "failures": 0}
        self.assertEqual(got, [{"successes": 0, "failures": 2, "keep": "long"}, clean, {"successes": 0, "failures": 2}, clean, clean])

    def test_the_sixth_level_of_exhaustion_kills_and_says_so(self):
        got = ask(DICE + STRIKE + """const go = (had) => { const r = strikeHero(at(5, { exhaustion: had }), { ...src, tableRules: lay({ dying: { settings: { exhaustion: 1 } } }) }, -5);
            return [r.hero.exhaustion, r.hero.deathSaves.failures, r.res.killed || null, r.res.events.some((e) => e.type === 'journal')]; };
          say([go(4), go(5)])""")
        self.assertEqual(got[0], [5, 0, None, False])
        self.assertEqual(got[1], [6, 3, "Ann dies: dropping to 0 brought the sixth level of exhaustion", True])


@unittest.skipUnless(NODE, "needs node")
class InPlainWords(unittest.TestCase):
    def test_a_changed_rule_does_not_contradict_itself(self):
        got = ask(DICE + """const { ruleSays } = await import(app + 'modes/sheet/houserules.js');
          const of = (set, id) => ruleSays(lay(set).get(id)).says;
          say([of({ 'critical-hits': { settings: { damage: 'most' } } }, 'critical-hits'), of({ rests: { settings: { shortRests: 2 } } }, 'rests'), of({ flanking: { on: true } }, 'flanking')])""")
        self.assertEqual(got[0], f"By the book: {RULES['critical-hits']['says']} At this table: What a critical hit does: The dice at their most, and a roll.")
        self.assertEqual(got[1], f"By the book: {RULES['rests']['says']} At this table: Short rests in a day: 2.")
        self.assertTrue(got[2].startswith(RULES["flanking"]["says"] + " What flanking gives: +2 to hit."), got[2])

    def test_the_search_finds_the_words_a_dm_types(self):
        got = ask(DICE + "const rules = lay({}); say(['haggle', 'crits', 'crit', 'rests', 'zzz', 'zzzs'].map((w) => T.searchRules(rules, w).map((r) => r.id)))")
        self.assertIn("haggling", got[0])
        self.assertIn("critical-hits", got[1])
        self.assertIn("critical-hits", got[2])
        self.assertIn("rests", got[3])
        self.assertEqual(got[4:], [[], []])

    def test_a_rule_that_moves_no_number_says_what_it_does_change(self):
        """All that are built and can be pressed, but the one that only says something."""
        bare = [i for i, r in RULES.items() if not r.get("waits") and not r.get("kept") and not r.get("switchWaits") and r.get("lock") != "always"
                and (not r.get("lock") or any(not s.get("waits") for s in r.get("settings", []))) and not r.get("acts")]
        self.assertEqual(bare, ["opportunity-attacks"])


class ThePickupGame(Ruled):
    def test_its_stamp_is_of_the_campaign_being_played(self):
        want = self.get("/api/table", token=self.kim).body["rules"]
        table.close_table()
        got = table.open_table("DM", None, None)
        self.assertIsNone(self.get("/api/table", token=got["token"]).body["rules"], "no campaign is marked")
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "active": True, "tableRules": SHOWN})
        now = self.get("/api/table", token=got["token"]).body
        self.assertEqual((now["rules"], now["campaignId"]), (want, None))
        self.assertRegex(want, r"\A[0-9a-f]{12}\Z")


    def test_a_campaign_made_active_later_is_the_one_that_is_played(self):
        """The table was opened with `camp`. Another is made active in the DM's Campaign: the phones play by that one."""
        def stamp():
            return self.get("/api/table", token=self.kim).body["rules"]
        first = stamp()
        rules = {"v": 1, "seen": 3, "set": {"flanking": {"on": True, "settings": {"gives": "adv"}}}, "own": []}
        self.sandbox.write_record("campaigns", "two", {"id": "two", "name": "Two", "active": True, "tableRules": rules})
        now = stamp()
        self.assertNotEqual(now, first)
        rules["set"]["flanking"]["settings"]["gives"] = "plus2"
        self.assertEqual(self.put("/api/campaigns/two?changed=tableRules", {"tableRules": rules}, token=self.dm).status, 200)
        self.assertNotIn(stamp(), (first, now))
        self.sandbox.write_record("campaigns", "two", {"id": "two", "name": "Two", "tableRules": rules})
        self.assertEqual(stamp(), first, "none is marked: the one the table was opened with")


class TheTickForFlanking(Played):
    def test_it_stands_beside_its_words_on_a_narrow_screen(self):
        self.change("flanking", "Fighting", "Turn it on")
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        dm.set_viewport_size({"width": 360, "height": 780})
        tick = dm.locator(".acts-aim input[type=checkbox]:visible")
        for _ in range(5):
            if tick.count():
                break
            dm.click("button:text-is('Next turn')")
            dm.wait_for_timeout(600)
        wide, high = tick.first.evaluate("(n) => [n.getBoundingClientRect().width, n.closest('label').getBoundingClientRect().height]")
        self.assertLessEqual(wide, 24)
        self.assertLess(high, 40, "its words are on one line")
        self.assertEqual(dm.evaluate("() => document.documentElement.scrollWidth <= 360"), True)


class SecretInPlay(Played):
    def blow(self, dm, who, n):
        row = self.line(dm, who)
        row.locator("input[type=number], input[inputmode=numeric]").first.fill(str(n))
        row.locator("button:text-is('Hit')").click()

    def test_a_secret_shock_is_offered_and_its_name_stays_with_the_dm(self):
        self.change("system-shock", "Dying and healing", "Turn it on", dc=18)
        kim = self.phone(MID)
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        self.tap(self.mech(), ".mech-side button:text-is('Keep it to yourself')")
        self.shows(self.mech(), "Secret. ", ".mech-side")
        self.came(lambda: "system-shock" in self.laid_all(), False)
        dm.wait_for_timeout(600)
        # Another number on another window of the DM's: the feed says nothing of it, coming back here does.
        page = self.mech()
        page.fill(".mech-number input", "19")
        self.foot(page, "Change now")
        self.came(lambda: self.disk("rules-dm", "c")["hidden"]["set"]["system-shock"]["settings"]["dc"], 19)
        dm.evaluate("() => window.dispatchEvent(new Event('focus'))")
        dm.wait_for_timeout(600)
        self.blow(dm, "Kim Ironhand", 15)
        self.shows(dm, "took 15 in one blow, half their hit points or more: system shock, Constitution DC 19.")
        self.press(dm, "Ask for the save")
        self.ask(dm, ability=None)
        self.shows(kim, "Constitution save", ".save-ask")
        self.assertNotIn("hock", kim.inner_text("body"))
        for path in ("encounters/current", "events", "campaigns", "table", "rules-dm"):
            self.assertNotIn(b"hock", self.get(f"/api/{path}", token=self.kim).raw, path)

    def laid_all(self):
        return (self.disk("campaigns", "c").get("tableRules") or {}).get("set") or {}


class ThePagesWords(AtATable):
    def test_who_is_not_counted_is_named(self):
        self.seat("Ann", "ann")
        page = self.open(rich=False, token=self.dm)
        self.rule(page, "flanking", "Fighting")
        text = self.side(page)
        self.assertRegex(text, r"Not counted, and the rule is for them too: Borin, ")
        self.assertNotRegex(text, r"Not counted, and[^\n]*Ann")
        self.fight()
        self.shows(page, "2 heroes have a melee attack: Ann and Borin", ".mech-side")
        self.assertNotRegex(self.side(page), r"Not counted, and[^\n]*Borin")

    def test_the_chances_change_and_the_page_says_so(self):
        self.seat("Ann", "ann")
        page = self.open(rich=False, token=self.dm)
        self.rule(page, "natural-rolls", "Fighting")
        self.shows(page, "The chances beside checks and saves do", ".mech-dry")
        self.foot(page, "Turn it on")
        self.shows(page, "Who it touches right now", ".mech-side")
        self.assertNotIn("moves no number on any sheet now", self.side(page))

    def test_a_set_says_what_it_throws_out(self):
        self.fight()
        page = self.open(rich=False, token=self.dm)
        self.rule(page, "initiative", "Fighting")
        page.click(".mech-options label:has-text('Each side once')")
        self.foot(page, "Change when this fight ends")
        page.wait_for_selector(".mech-wait")
        page.click(".mech-line button:text-is('Sets')")
        page.click("button[aria-label='Look at As the 2024 rules']")
        self.shows(page, "A change of Initiative waited for the fight to end.", ".mech-side")
        self.foot(page, "Take this set")
        self.until(page, "() => !document.querySelector('.mech-list').textContent.includes('Waiting')")

    def test_the_players_page_opens_at_its_top(self):
        ann = self.seat("Ann", "ann")
        self.camp(set={"critical-hits": {"on": True, "settings": {"damage": "most"}}, "flanking": {"on": True}, "initiative": {"on": True, "settings": {"rolls": "sides"}},
                       "rests": {"on": True, "settings": {"length": "slow", "hitPoints": "none"}}, "opportunity-attacks": {"on": False}, "natural-rolls": {"on": True}})
        phone = self.page(role="player", token=ann, last="ann")
        phone.set_viewport_size({"width": 380, "height": 640})
        phone.goto(f"{self.base}/#sheet")
        phone.click("button:text-is('House rules at this table (6)')")
        self.shows(phone, "Rules your DM has shown you: 6.", ".house")
        at, top, room = phone.evaluate("() => { const s = document.querySelector('.action-sheet'); return [document.activeElement.textContent, s.scrollTop, s.scrollHeight - s.clientHeight]; }")
        self.assertGreater(room, 20, "it is longer than the screen")
        self.assertEqual((at, top), ("House rules at this table", 0))
        phone.keyboard.press("Escape")
        self.until(phone, "() => !document.querySelector('.house')")


class ByKeyboard(Desk):
    def test_a_press_does_not_lose_the_place_and_the_button_is_in_sight(self):
        self.heroes()
        self.camp()
        for high in (900, 700):
            with self.subTest(high):
                page = self.open(rich=False, size={"width": 1200, "height": high})
                self.rule(page, "dying", "Dying and healing")
                page.locator(".mech-number button").last.click()
                self.until(page, """() => { const b = document.querySelector('.mech-foot button'); const r = b.getBoundingClientRect();
                  return r.bottom <= innerHeight && document.elementFromPoint(r.left + 5, r.top + 5) === b; }""", timeout=4)
        self.rule(page, "flanking", "Fighting")
        page.wait_for_selector(".mech-foot button:text-is('Turn it on')")
        page.evaluate("async () => { (await import('/ui/taps.js')).newTap('dm-mechanics'); document.querySelector('.mech-foot button').focus(); }")
        page.keyboard.press("Enter")
        self.until(page, "() => document.activeElement?.textContent === 'Turn it off'")
        page.keyboard.press("Escape")
        self.until(page, "() => !document.querySelector('.mech.is-open')")


class OldCampaign(Played):
    def test_the_first_change_that_waits_comes_when_the_fight_ends(self):
        self.assertNotIn("tableRules", self.disk("campaigns", "c"))
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        page = self.mech()
        page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, "initiative", "Fighting")
        page.click(".mech-options label:has-text('Each side once')")
        self.foot(page, "Change when this fight ends")
        page.wait_for_selector(".mech-wait")
        # Only the Screen is there to do it.
        page.close()
        self.heard_all(dm)
        dm.evaluate("async () => (await import('/modes/dm/runner.js')).endFight()")
        self.came(lambda: self.laid("initiative").get("settings", {}).get("rolls"), "sides")


for name in [n for n in dir(AtATable) if n.startswith("test_")]:
    setattr(ThePagesWords, name, None)   # its own file runs them
del Played, Desk, AtATable, Ruled      # their own files run them


if __name__ == "__main__":
    unittest.main()
