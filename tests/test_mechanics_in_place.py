"""The rules of the table, on the screens that came beside them: the menu, the
search, Now, the one screen of the DM, and a word to one person in the Story.

What a rule does by itself is in tests/test_rules_at_play.py. Here is only what
goes wrong where two pieces of work meet.
"""
from __future__ import annotations

import unittest

from tests._harness import hurt
from tests.doors import hero_page, you
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_rules_at_play import DICE
from tests.test_screen import Bell, setUpModule, tearDownModule  # noqa: F401  (the server and the browser of these tests)
from tests.test_tablerules_secret import SECRETS, Ruled, line
from tests.test_v37_fight import Table
from tests.test_words import Screens

OWN = {"id": "own-marsh1", "family": "journey", "name": "The Marsh Hunts", "kind": "words", "carried": "words", "says": "Something follows them.", "source": {"from": "own"}}
RULES = {"flanking": {"on": True, "settings": {"gives": "plus2"}}}


@unittest.skipUnless(NODE, "needs node")
class TheNumbers(unittest.TestCase):
    def test_the_dm_has_the_page_in_the_workshop(self):
        got = ask("""const p = await import(app + 'core/places.js'); const ids = ['dm-screen', 'dm-deck', 'dm-prep', 'dm-story', 'dm-mechanics', 'dm-setup', 'lobby', 'now', 'sheet', 'settings'];
          console.log(JSON.stringify([p.menuOf('dm', ids).more, p.menuOf('player', ids).more]));""")
        self.assertEqual(got, [["dm-prep", "dm-story", "dm-mechanics", "dm-setup", "lobby"], ["lobby", "settings"]])

    def test_the_chances_of_a_check_and_of_a_save(self):
        got = ask(DICE + """const s = await import(app + 'core/screen.js');
          const two = [['A', 5], ['B', 30]].map(([name, mod]) => ({ name, skills: { stealth: { mod } }, saves: { dex: { mod } } }));
          const check = { skill: 'stealth', tool: null, ability: '', save: null }, save = { ...check, skill: null, save: 'dex' };
          const odds = (a, dc, rules) => s.oddsOf(two, a, dc, rules).each.map((x) => [Math.round(x.p * 100), x.needs]);
          const only = lay({ 'natural-rolls': { on: true, settings: { checks: false, saves: true } } });
          say([odds(check, 30), odds(check, 30, lay({})), odds(save, 30, only), odds(check, 30, only), odds(check, 30, lay({ 'natural-rolls': { on: true } }))]);""")
        book, faces = [[0, 21], [100, 1]], [[5, 20], [95, 2]]
        self.assertEqual(got, [book, book, faces, book, faces])

    def test_the_chances_count_what_the_players_own_phone_counts(self):
        """Advantage, a die that is added, a save the rules fail: DC 15 at +4 is 10 faces of 20."""
        got = ask(DICE + """const s = await import(app + 'core/screen.js');
          const h = (name, more = {}) => ({ name, saves: { dex: { mod: 4, ...more } } });
          const all = [h('A'), h('B', { advantage: true }), h('C', { disadvantage: true }), h('D', { dice: [{ dice: '1d4' }] }), h('E', { fails: true }), h('F', { advantage: true, disadvantage: true })];
          const sheet = { name: 'G', skills: {}, checkFor: ({ skill }) => ({ mod: 2, skill, label: 'x', advantage: true }) };
          say([s.oddsOf(all, { save: 'dex' }, 15).each.map((x) => [Math.round(x.p * 1000), s.needWords(x)]),
            Math.round(s.oddsOf([sheet], { skill: 'stealth', tool: null, ability: '', save: null }, 13).any * 100)]);""")
        self.assertEqual(got, [[[500, "+4, needs 11"], [750, "+4 with advantage, needs 11"], [250, "+4 with disadvantage, needs 11"], [625, "+4 +1d4, needs 11"],
                                [0, "fails by the rules"], [500, "+4, needs 11"]], 75])

    def test_a_critical_hit_in_the_forecast_and_who_is_spared(self):
        """1d8 + 3 at +5 against AC 15: a hit on 11 faces, one of them critical."""
        got = ask(DICE + """const s = await import(app + 'core/screen.js');
          const h = (level) => ({ name: 'A', level, saves: { dex: { mod: 30 } }, attacks: [{ name: 'Axe', attackBonus: 5, damage: '1d8', damageBonus: 3, perAction: 1 }] });
          const foe = { stat: { name: 'Rat', ac: 15, hp: 30, actions: [{ name: 'Bite', text: 'Melee Weapon Attack: +5 to hit, reach 5 ft. Hit: 7 (1d8 + 3) Piercing damage.' }] }, hp: 30, max: 30, ac: 15 };
          const breath = { actions: [{ name: 'Spit', text: 'Each creature must make a DC 13 Dexterity saving throw, taking 10 (3d6) fire damage on a failed save, or no damage on a successful one.' }] };
          const by = (settings) => lay({ 'critical-hits': { settings } });
          const row = (rules, level = 1) => { const [r] = s.duels([{ d: h(level), ac: 15 }], foe, rules); return [r.dealt, r.taken].map((x) => Math.round(x * 1000) / 1000); };
          const f = (rules) => s.forecast([{ d: h(1), hp: 30, max: 30, ac: 15 }], [foe], 0, rules).points[1];
          say([row(), row(lay({})), row(by({ damage: 'all' })), row(by({ damage: 'most', plainBelow: 5 })), row(by({ damage: 'most', plainBelow: 5 }), 5),
            f().them > f(by({ damage: 'most' })).them, f().us === f(by({ plainBelow: 5 })).us, f().us < f(by({ plainBelow: 5 })).us,
            [undefined, lay({ 'natural-rolls': { on: true } })].map((r) => Math.round(s.foeHits(breath, 15, h(1).saves, { rules: r }).hit * 100))]);""")
        plain, twice, both, most = 7.5 * 10 / 20, 12 / 20, 15 / 20, 15.5 / 20
        book = [round(plain + twice, 3)] * 2
        self.assertEqual(got[:5], [book, book, [round(plain + both, 3)] * 2, [round(plain + most, 3), round(7.5 * 11 / 20, 3)], [round(plain + most, 3)] * 2])
        self.assertEqual(got[5:], [True, False, True, [0, 5]])


class OnTheDmsScreen(Screens):
    def test_who_is_poisoned_has_the_chances_of_the_poisoned(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "conditions": ["Poisoned"]})
        desk = self.open("dm-screen", role="dm")
        desk.wait_for_selector("[data-scr-odds] table", state="attached")
        desk.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
        desk.select_option("[data-keep='scr:odds-what']", "athletics")
        self.shows(desk, "with disadvantage, needs", "[data-scr-odds] table")
        self.assertEqual(desk.crashed, [])


class InTheStory(Ruled):
    def test_a_word_a_rule_and_the_screen_in_one_answer(self):
        """Each half has its own cut in redact_events and redact_campaign. A line of one must not pass by the other's."""
        bo = self.join(self.get("/api/table", token=self.dm).body["code"], "Bo")["token"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": "bo"}, token=bo).status, 200)
        self.sandbox.write_record("campaigns", "camp", {**self.get("/api/campaigns/camp", token=self.dm).body, "screen": {"house": [{"id": "h", "text": "SCREENWORDS", "on": True}]}})
        self.assertEqual(self.post("/api/events", {"id": "w-1", "type": "word", "characterId": "kim", "campaignId": "camp", "payload": {"to": "bo", "text": "BETWEENTHEM"}}, token=self.kim).status, 200)
        self.write(line(1, "rule_changed", "own-q7ra", on=True), line(2, "rule_changed", "flanking", on=True), {**line(3, "roll", None), "rule": "own-q7ra"})
        for who, token, wrote in (("Kim", self.kim, True), ("Bo", bo, False)):
            with self.subTest(who):
                lines = self.get("/api/events", token=token).body
                self.assertEqual([(e["type"], e["payload"].get("rule")) for e in lines if e["type"].startswith("rule") or e.get("rule")], [("rule_changed", "flanking")])
                self.assertEqual([(e["payload"], e["wrote"]) for e in lines if e["type"] == "word"], [({"to": "bo", "text": "BETWEENTHEM"}, wrote)])
                for path in ("campaigns/camp", "campaigns", "events"):
                    raw = self.get(f"/api/{path}", token=token).raw
                    for secret in (*SECRETS, "SCREENWORDS"):
                        self.assertNotIn(secret.encode(), raw, path)
        mine = self.get("/api/events", token=self.dm)
        self.assertNotIn(b"BETWEENTHEM", mine.raw)
        self.assertEqual(len([e for e in mine.body if e["type"] == "rule_changed"]), 2)


class OnThePhone(Table):
    def lay(self, rules, own=()):
        got = self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 2, "set": rules, "own": list(own)}}, token=self.dm)
        self.assertEqual(got.status // 100, 2, got.raw)

    def test_now_knows_the_rests_and_what_is_kept(self):
        self.lay({"rests": {"settings": {"shortRests": 1}}, "dying": {"settings": {"keep": "long"}}})
        self.keep("characters", {**hero("kim", "Kim Ironhand", hp=5), "deathSaves": {"successes": 0, "failures": 2, "keep": "long"}})
        page = self.open("now", token=self.kim)
        for at in ("now", "hero", "now"):
            page.click(f"#modes [data-place='{at}']")
            if at == "now":
                you(page)
            else:
                hero_page(page, "defences")
            self.shows(page, "2 failed death saves still count, until a long rest.", ".action-sheet" if at == "now" else "main")
            page.click(".action-sheet button:text-is('Back')" if at == "now" else ".f-back")
            page.click("[data-keep='now:rest']" if at == "now" else "[data-door='rest']")
            self.shows(page, "The table allows 1 short rest a day.", ".action-sheet")
            page.click(".action-sheet button:text-is('Back')")
        page.click("[data-keep='now:rest']")
        short = page.locator(".action-sheet .hero-rests button:text-is('Short rest')")
        short.click()
        page.click("button:text-is('Take the rest')")
        self.shows(page, "You have taken it.", ".action-sheet")
        self.assertTrue(short.is_disabled())
        self.assertEqual(page.crashed, [])

    def test_the_bar_goes_by_the_rules_on_every_screen(self):
        self.lay({"instant-death": {"on": True}, "dying": {"settings": {"exhaustion": 1}}})
        page = self.open("pack", token=self.kim)
        hurt(page, 28)
        self.came(lambda: [self.disk("characters", "kim").get("exhaustion"), self.disk("characters", "kim")["hp"]["current"]], [1, 0])
        self.keep("characters", hero("kim", "Kim Ironhand"))
        page = self.open("pack", token=self.kim)
        hurt(page, 56)
        self.told(page, "dies at once")
        self.came(lambda: (self.disk("characters", "kim").get("deathSaves") or {}).get("failures"), 3)

    def test_a_player_finds_what_was_shown_and_no_secret(self):
        self.keep("rules-dm", {"id": "c", "hidden": {"set": {}, "own": [{**OWN, "on": True}]}})
        self.lay(RULES)
        page = self.open("pack", token=self.kim)
        page.set_viewport_size({"width": 360, "height": 740})
        self.assertEqual(self.find(page, "marsh hunts"), [])
        self.assertNotIn("Critical hits", self.find(page, "critical hits"), "it is as in the book, and the page of theirs has it not")
        self.assertIn("House rules at this table", self.find(page, "house rules"))
        self.assertIn("Flanking", self.find(page, "flanking"))
        page.click("[aria-labelledby='find-g-house'] .find-row:has-text('Flanking')")
        self.shows(page, "What flanking gives: +2 to hit", ".find-read")
        self.press(page, "Read the house rules", ".find")
        self.shows(page, "Rules your DM has shown you: 1.", ".house")
        self.assertEqual(page.crashed, [])

    def find(self, page, words):
        if not page.locator(".find").count():
            page.keyboard.press("Control+k")
        page.fill(".find input", words)
        page.wait_for_function("() => { const s = document.querySelector('.find-status'); return s && s.textContent && !/Still/.test(s.textContent); }")
        page.wait_for_timeout(250)
        return page.evaluate("() => [...document.querySelectorAll('.find-row:not(.is-more) .find-name')].map((n) => n.textContent)")

    def test_the_owner_who_plays_does_not_find_a_secret_line(self):
        """With no table open the server answers this computer as its owner, so the search itself holds back."""
        self.post("/api/table/close", {}, token=self.dm)
        self.keep("campaigns", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 2, "set": RULES, "own": []}})
        self.keep("rules-dm", {"id": "c", "hidden": {"set": {}, "own": [{**OWN, "on": True}]}})
        self.assertEqual(self.post("/api/events", [
            {"id": f"r-{rid}", "type": "rule_changed", "characterId": None, "campaignId": "c", "summary": f"The DM turned {name} on", "payload": {"rule": rid, "on": True}}
            for rid, name in (("flanking", "Flanking"), ("own-marsh1", "The Marsh Hunts"))]).status, 200)
        page = self.open("sheet")
        page.wait_for_function("async () => (await import('/core/store.js')).getState().tableRules")
        self.assertEqual(self.find(page, "marsh hunts"), [])
        self.assertIn("The DM turned Flanking on", self.find(page, "flanking on"))
        self.assertNotIn("Every rule of this table", page.inner_text(".find"))

    def test_a_rule_hidden_while_the_owner_searches_takes_its_old_line_with_it(self):
        self.post("/api/table/close", {}, token=self.dm)
        open_ = {"v": 1, "seen": 2, "set": {**RULES, "own-marsh1": {"on": True}}, "own": [OWN]}
        self.keep("campaigns", {**self.disk("campaigns", "c"), "tableRules": open_})
        self.assertEqual(self.post("/api/events", [{"id": "r-1", "type": "rule_changed", "characterId": None, "campaignId": "c",
            "summary": "The DM turned The Marsh Hunts on", "payload": {"rule": "own-marsh1", "on": True}}]).status, 200)
        page = self.open("sheet")
        page.wait_for_function("async () => (await import('/core/store.js')).getState().tableRules")
        self.assertIn("The DM turned The Marsh Hunts on", self.find(page, "marsh hunts"))
        # Another window of the DM's makes it secret; Find stays open here.
        for path, body in (("rules-dm", {"id": "c", "hidden": {"set": {}, "own": [{**OWN, "on": True}]}}),
                           ("campaigns", {**self.disk("campaigns", "c"), "tableRules": {**open_, "set": RULES, "own": []}})):
            self.assertEqual(self.put(f"/api/{path}/c", body).status // 100, 2)
        page.wait_for_function("async () => { const r = (await import('/core/store.js')).getState().tableRules.get('own-marsh1'); return !r || r.secret; }")
        self.came(lambda: self.find(page, "marsh hunts"), [])
        self.assertIn("Flanking", self.find(page, "flanking"))
        self.assertEqual(page.crashed, [])


class OnTheOneScreen(Bell):
    def lay(self, rules):
        self.keep("campaigns", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 2, "set": rules, "own": []}})

    def test_the_page_is_reached_on_a_desk_and_a_phone_and_found(self):
        self.lay(RULES)
        for width, high in ((1366, 768), (360, 740)):
            with self.subTest(width):
                page = self.desk()
                page.set_viewport_size({"width": width, "height": high})
                page.click("#workshop")
                page.click("#workshop-list [data-mode='dm-mechanics']")
                page.wait_for_selector(".mech-list")
                self.assertEqual(page.get_attribute("#workshop", "aria-current"), "true")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
                self.assertEqual(page.crashed, [])
        page = self.desk()
        page.set_viewport_size({"width": 1366, "height": 768})
        self.assertIn("Mechanics", OnThePhone.find(self, page, "mechanics"))
        self.assertIn("Critical hits", OnThePhone.find(self, page, "critical hits"))
        page.click("[aria-labelledby='find-g-house'] .find-row:has-text('Critical hits')")
        self.press(page, "Open Mechanics", ".find")
        self.shows(page, "Critical hits", ".mech-side h3")

    def test_the_screen_says_what_is_played_another_way(self):
        page = self.desk()
        self.tab(page, "Main")
        page.click("[data-keep='scr:fold:numbers'] > summary")          # under the board, while it is got ready
        self.assertEqual(page.locator("summary:has-text('At this table')").count(), 0)
        page.select_option("[data-keep='scr:odds-what']", "arcana")
        page.click("[data-keep='scr:dc:30']")
        self.shows(page, "Nobody can make this", "[data-scr-odds]")
        # Another window of the DM's changes the rules: this one follows by itself.
        other = self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 2, "set": {**RULES, "natural-rolls": {"on": True}}, "own": []}})
        self.assertEqual(other.status // 100, 2, other.raw)
        self.shows(page, "At this table (2)", "main")
        self.shows(page, "Hard for anybody", "[data-scr-odds]")
        self.tab(page, "Campaign")
        self.shows(page, "The app counts by the book with 2 changes.", "main")
        self.assertNotIn("You play by the book", self.words(page))
        self.tab(page, "Main")
        page.click("button[aria-label='Open the rule: Flanking']")
        self.shows(page, "Flanking", ".mech-side h3")
        self.assertEqual(page.crashed, [])


    def test_the_list_says_what_is_secret_and_what_each_rule_gives(self):
        self.keep("rules-dm", {"id": "c", "hidden": {"set": {"system-shock": {"on": True, "settings": {"dc": 14}}, "own-marsh1": {"on": True}}, "own": [OWN]}})
        self.lay({**RULES, "critical-hits": {"settings": {"damage": "most"}}})
        page = self.desk()
        self.tab(page, "Main")
        page.click("[data-keep='scr:fold:numbers'] > summary")          # under the board, while it is got ready
        self.shows(page, "At this table (4)", "main")
        rows = page.evaluate("""() => { const f = [...document.querySelectorAll('main details')].find((d) => /^At this table/.test(d.innerText));
          return Object.fromEntries([...f.querySelectorAll('tr')].map((r) => [r.querySelector('button').innerText, r.innerText])); }""")
        self.assertEqual({k: "Secret" in v for k, v in rows.items()}, {"Flanking": False, "Critical hits": False, "System shock": True, "The Marsh Hunts": True})
        self.assertIn("What flanking gives: +2 to hit", rows["Flanking"], "the book has no flanking, so where it starts is news too")
        # Of a rule of the book only what is different.
        self.assertEqual(rows["Critical hits"].count(":"), 1, rows)
        self.assertEqual(page.crashed, [])


class BesideEveryTab(Table):
    def test_a_great_blow_waits_beside_every_tab(self):
        self.keep("campaigns", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 2, "set": {"system-shock": {"on": True, "settings": {"dc": 14}}}, "own": []}})
        dm = self.desk()
        dm.wait_for_function("async () => (await import('/core/store.js')).getState().tableRules")
        self.fight(dm, ("Goblin Warrior", 1))
        dm.evaluate("async () => { const r = await import('/modes/dm/runner.js'); await r.blow(r.state.combatants.find((c) => c.characterId === 'kim').id, -15); }")
        dm.evaluate("() => { location.hash = '#dm-screen/talk'; }")
        self.shows(dm, "system shock, Constitution DC 14", ".desk-waits")
        self.assertEqual(dm.inner_text(".desk-waits .chip"), "1")
        # A phone that plays by the older rules is told of there too.
        self.assertEqual(self.post("/api/events", {"id": "old-1", "type": "roll", "characterId": "kim", "campaignId": "c", "rules": "older",
                                                   "payload": {"kind": "check", "label": "x", "total": 7}}, token=self.dm).status, 200)
        self.shows(dm, "Kim Ironhand's phone has not got the newest rules of this table yet.", ".desk-waits")
        self.assertEqual(dm.crashed, [])

    def test_a_waiting_change_leads_back_to_the_fight(self):
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        dm.evaluate("() => { location.hash = '#dm-mechanics'; }")
        self.press(dm, "Back to the fight")
        self.until(dm, "() => location.hash === '#dm-screen/combat'")
        dm.wait_for_selector(".combatant:has-text('Goblin Warrior')")


del Ruled, Table, Bell      # their own files run them

if __name__ == "__main__":
    unittest.main()
