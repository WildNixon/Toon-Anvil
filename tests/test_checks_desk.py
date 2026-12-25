"""A check on the DM's desk: weighed before it is asked, scored after, and
kept to the desk. A foe's skills are rolled in the fight, for the DM alone.

The scoring is asked of the shipped modules in node. Then a DM's page and a
player's page sit at one table, and all that the player's page is sent is read
for the DC.
"""
from __future__ import annotations

import json
import re
import unittest

import tests.test_link as link
from tests.test_items import NODE, Screens, ask
from tests.test_link import hero

START = """
const { derive } = await import(app + 'core/derive.js');
const { passive, partyRow, heroCheck, isCheck, takeCheckRolls } = await import(app + 'modes/dm/party.js');
const equipment = await read('compendium/equipment.json');
const sources = { equipment, classes: await read('compendium/classes.json'), srdEffects: await read('srd-effects.json'),
  backgrounds: [], species: [], feats: [], homebrew: [] };
const hero = (more) => ({ abilities: { str: 16, dex: 14, con: 10, int: 12, wis: 8, cha: 13 }, classes: [{ class: 'rogue', level: 3 }],
  skills: ['stealth', 'sleight of hand'], ...more });
const sheet = (more) => derive(hero(more), sources);
const say = (x) => console.log(JSON.stringify(x));
"""


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class TheSums(unittest.TestCase):
    def test_a_passive_score_has_the_five_in_it_for_every_skill(self):
        got = ask(START + """
const boon = (on, mode) => ({ id: 'f', name: 'A boon', effects: [{ type: 'advantage_rule', on, mode }] });
const h = hero({ features: [boon('Insight checks'), boon('Investigation checks', 'disadvantage')] });
const rows = [hero(), hero({ conditions: ['Poisoned'] })];
say(rows.map((x) => { const d = derive(x, sources); const r = partyRow(x, sources);
  return { d: ['perception', 'investigation', 'insight', 'stealth'].map((s) => [d.skills[s].mod, passive(d, s)]), row: [r.perception, r.investigation, r.insight] }; }));""")
        for row, five in zip(got, (0, -5)):
            self.assertEqual([p for _, p in row["d"]], [10 + mod + five for mod, _ in row["d"]])
            self.assertEqual(row["row"], [p for _, p in row["d"][:3]])

    def test_a_hero_with_the_tool_and_one_without(self):
        got = ask(START + """
const both = { tool: "Thieves' Tools", skill: 'sleight of hand' };
const [rogue, wizard] = [sheet(), sheet({ classes: [{ class: 'wizard', level: 3 }], skills: ['arcana'] })];
const see = (d, x) => { const c = heroCheck(d, x, equipment); return c && [c.own.mod, c.own.advantage, c.lacks, c.names[0].kind, c.names[0].label]; };
say([see(rogue, { tool: "Thieves' Tools" }), see(rogue, both), see(wizard, { tool: "Thieves' Tools" }), see(wizard, both),
  see(wizard, { ...both, ability: 'int' }), see(rogue, { skill: 'stealth' }), see(wizard, { tool: 'Bone Harp' }),
  see(wizard, { tool: 'Bone Harp', ability: 'cha' })]);""")
        self.assertEqual(got, [
            [4, False, False, "tool", "Thieves' Tools"],
            [4, True, False, "tool", "Thieves' Tools with Sleight of Hand"],
            [2, False, True, "check", "Dexterity check"],
            [2, False, True, "skill", "Sleight of hand"],
            [1, False, True, "skill", "Sleight of Hand with Intelligence"],
            [4, False, False, "skill", "Stealth"],
            None,
            [1, False, True, "check", "Charisma check"]])

    def test_a_raging_hero_may_roll_it_with_strength(self):
        got = ask(START + """
const d = sheet({ classes: [{ class: 'barbarian', level: 3 }], skills: ['stealth'], toggles: { rage: 'raging' }, toggleState: { rage: 'raging' } });
const c = heroCheck(d, { skill: 'stealth' }, equipment);
say([d.skills.stealth.other?.ability || null, c.own.ability, c.names.map((n) => n.label), heroCheck(d, { skill: 'stealth', ability: 'dex' }, equipment).names.length]);""")
        self.assertEqual(got, ["str", "str", ["Stealth", "Stealth with Strength"], 1])

    def test_which_ability_is_better_goes_by_the_dc(self):
        got = ask(START + """
const { checkChance } = await import(app + 'core/fight.js');
const d = sheet({ classes: [{ class: 'barbarian', level: 4 }], abilities: { str: 12, dex: 20, con: 10, int: 10, wis: 10, cha: 10 }, skills: ['stealth'], toggles: { rage: 'raging' } });
say([undefined, 15, 20, 25].map((dc) => { const { own } = heroCheck(d, { skill: 'stealth' }, equipment, dc); return [own.ability, dc ? Math.round(checkChance(own, dc) * 1e4) / 100 : own.passive]; }));""")
        self.assertEqual(got, [["str", 18], ["str", 69.75], ["dex", 40], ["dex", 15]])

    def test_which_rolls_are_the_check(self):
        got = ask(START + """
const names = [{ kind: 'skill', label: 'Sleight of hand' }];
say([['skill', 'Sleight of Hand'], ['skill', 'Sleight of hand, with Tactical Mind'], ['effect', 'Sleight of hand, with Bardic Inspiration'],
  ['save', 'Sleight of hand'], ['skill', 'Stealth'], ['tool', "Thieves' Tools with Sleight of Hand"], ['skill', 'Sleight of Hand with Strength'],
  ['effect', 'Bardic Inspiration']].map(([kind, label]) => isCheck({ kind, label }, names)));""")
        self.assertEqual(got, ["roll", "with Tactical Mind", "with Bardic Inspiration", None, None, None, None, None])

    def test_only_rolls_after_the_press_and_the_last_one_stands(self):
        got = ask(START + """
let n = 0;
// The times are nonsense on purpose: a phone's clock may be an hour out.
const ev = (who, total, label = 'Stealth', kind = 'skill') => ({ id: `e${n += 1}`, ts: new Date(9e11 - n * 6e4).toISOString(), type: 'roll', characterId: who, payload: { kind, label, total } });
const namesOf = (id) => (id === 'gone' ? undefined : [{ kind: 'skill', label: 'Stealth' }]);
const watch = (mark) => ({ mark, seen: new Set(), got: new Map() });
const list = (w) => Object.fromEntries(w.got);
const log = [ev('kim', 25), ev('ada', 24)];
const w = watch(log[1].id);
const out = [takeCheckRolls(w, log, namesOf)];
// A die laid on the roll from before is that roll still, and not this check.
log.push(ev('ada', 28, 'Stealth, with Bardic Inspiration', 'effect'), ev('kim', 9), ev('kim', 30, 'Perception'), ev('gone', 12), ev('ada', NaN));
out.push(takeCheckRolls(w, log, namesOf), list(w));
out.push(takeCheckRolls(w, log, namesOf));
log.push(ev('kim', 14, 'Stealth, with Bardic Inspiration', 'effect'), ev('ada', 11));
takeCheckRolls(w, log, namesOf); out.push(list(w));
log.push(ev('kim', 6));
takeCheckRolls(w, log, namesOf); out.push(list(w).kim);
// What the DM typed since is not undone by reading the same lines again.
w.got.set('kim', { total: 20, note: 'typed by you' });
takeCheckRolls(w, log, namesOf); out.push(list(w).kim.total);
const first = watch(null); takeCheckRolls(first, log.slice(0, 1), namesOf); out.push(list(first).kim.total);
say(out);""")
        self.assertEqual(got, [
            False, True, {"kim": {"total": 9, "note": ""}}, False,
            {"kim": {"total": 14, "note": "rolled again, with Bardic Inspiration"}, "ada": {"total": 11, "note": ""}},
            {"total": 6, "note": "rolled again"}, 20, 25])


def setUpModule():
    if link.sync_playwright is None:
        return
    link._pw = link.sync_playwright().start()
    try:
        link._browser = link.gym.launch(link._pw)
    except Exception as exc:                                     # noqa: BLE001
        print(f"no browser, so the browser tests are skipped: {type(exc).__name__}")


def tearDownModule():
    link.close_browser()
    link._pw = link._browser = None


ROGUE = {**hero("ada", "Ada Reed"), "classes": [{"class": "rogue", "subclass": None, "level": 3}],
         "abilities": {"str": 8, "dex": 16, "con": 12, "int": 12, "wis": 10, "cha": 10},
         "skills": ["stealth", "sleight of hand"]}
FOLD = "[data-keep='party:check']"


class AtTheTable(Screens):
    PACK = []

    def setUp(self):
        super().setUp()
        self.keep("characters", ROGUE)
        self.host()
        self.kim = self.seat("Kim", "kim")

    def opened(self, mode, token, role):
        page = self.page(token=token, role=role, last="kim")
        page.crashed, page.sent, page.asked = [], [], []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        # The stream is read by the page alone, so the page notes what it says.
        page.add_init_script("""window.streamed = []; const Own = window.EventSource;
window.EventSource = class extends Own { constructor(...a) { super(...a); this.addEventListener('message', (e) => window.streamed.push(e.data)); } };""")
        page.on("request", lambda r: page.asked.append(f"{r.url} {r.post_data or ''}"))

        page.on("response", lambda r: page.sent.append(r) if "/api/" in r.url and "/stream" not in r.url else None)
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        return page

    def reached(self, page):
        """Every word the server sent this page, by request and by stream."""
        words = page.evaluate("() => window.streamed")
        self.assertTrue(words, "this reads what the page is sent")
        return words + [r.text() for r in page.sent if r.status == 200]

    def desk(self):
        page = self.opened("dm-stage", self.dm, "dm")
        page.click(f"{FOLD} > summary")
        return page

    def rolls(self):
        path = self.sandbox.data / "events.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [e["payload"] for e in map(json.loads, lines) if e["type"] == "roll"]

    def roll(self, page, skill):
        before = len(self.rolls())
        page.click(f".skill:has(.skill-name:text-matches('^{skill}'))")
        self.came(lambda: len(self.rolls()), before + 1)
        return self.rolls()[-1]["total"]

    def line(self, page, who):
        return page.locator(f"{FOLD} li[data-hero='{who}']")

    def test_the_player_rolls_and_the_desk_scores_it(self):
        desk, phone = self.desk(), self.opened("sheet", self.kim, "player")
        other = self.opened("table", self.seat("Mo"), "player")      # the Party screen, with everybody's dice
        self.roll(phone, "Stealth")                                  # before anybody asked
        desk.select_option(f"{FOLD} [data-keep='party:check:what']", "s:stealth")
        desk.fill(f"{FOLD} [data-keep='party:check:dc']", "87")
        self.press(desk, "Watch for it", FOLD)
        self.shows(desk, "still to roll Stealth", f"{FOLD} li[data-hero='kim']")
        # The DM is typing Ada's total, with a fold open, when Kim's comes in.
        desk.click("summary:text-is('What they carry')")
        desk.click(f"{FOLD} [data-keep='party:check:total:ada']")
        desk.keyboard.type("1")
        desk.evaluate("() => { document.querySelector('.cockpit').mine = true; }")
        self.roll(phone, "Perception")                               # another check
        total = self.roll(phone, "Stealth")
        self.shows(desk, f"{total} failed", f"{FOLD} li[data-hero='kim']")
        self.assertNotIn("again", self.line(desk, "kim").inner_text())
        self.assertEqual(desk.evaluate("""() => [document.querySelector('.cockpit').mine, document.activeElement.dataset.keep,
          document.activeElement.value, document.querySelector('[data-keep="party:packs"]').open]"""),
          [True, "party:check:total:ada", "1", True])
        desk.keyboard.type("9")
        desk.keyboard.press("Enter")
        self.shows(desk, "19 failed, typed by you", f"{FOLD} li[data-hero='ada']")
        self.shows(desk, "0 of 2 passed. Fewer than half: the group fails.", f"{FOLD} [data-tally]")

        # The Stage draws itself again for a hero that was hurt, and the watch goes on.
        self.hit("kim", 12)
        self.until(desk, "() => document.querySelector('.party-now').innerText.includes('12/28')")
        self.shows(desk, f"{total} failed", f"{FOLD} li[data-hero='kim']")
        total = self.roll(phone, "Stealth")
        self.shows(desk, f"{total} failed, rolled again", f"{FOLD} li[data-hero='kim']")

        # Nothing that left the desk or reached the phone holds the DC, and no verdict either.
        for page in (phone, other):
            self.heard_all(page)
        self.shows(other, f"Stealth\n{total}", "[data-feed='dice']")
        dc = re.compile(r"(?<![\w.])87(?!\w)")
        reached = self.reached(phone) + self.reached(other)
        self.assertTrue(any('"roll"' in x for x in reached), "a phone reads the rolls")
        kept = [p.read_text(encoding="utf-8") for p in self.sandbox.data.rglob("*.json*")]
        stored = desk.evaluate("() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, location.href])")
        for where, words in (("the phones", reached), ("the desk's requests", [x for x in desk.asked if "/api/" in x]),
                             ("the server's files", kept), ("this browser", [stored])):
            self.assertEqual([x[:300] for x in words if dc.search(x)], [], where)
        self.assertFalse([x for x in reached if "passed" in x or '"failed"' in x])
        self.assertEqual({k for r in self.rolls() for k in r} - {"kind", "label", "faces", "nat", "total", "advantage",
                                                                "disadvantage", "crit", "fumble"}, set())

        # The DM thinks again about the DC, takes one out, puts her back, and stops.
        desk.fill(f"{FOLD} [data-keep='party:check:dc']", "1")
        self.shows(desk, "2 of 2 passed. At least half: the group passes.", f"{FOLD} [data-tally]")
        desk.click(f"{FOLD} button[aria-label='Take Ada Reed out of the check']")
        self.assertEqual(self.line(desk, "ada").count(), 0)
        self.press(desk, "Put Ada Reed back", FOLD)
        self.shows(desk, "19 passed", f"{FOLD} li[data-hero='ada']")
        self.press(desk, "Stop watching", FOLD)
        self.assertEqual(desk.locator(f"{FOLD}[open] button:text-is('Watch for it')").count(), 1)
        self.assertEqual(desk.crashed + phone.crashed + other.crashed, [])

    def test_a_roll_heard_while_the_dm_is_on_another_screen(self):
        desk, phone = self.desk(), self.opened("sheet", self.kim, "player")
        self.press(desk, "Watch for it", FOLD)
        self.shows(desk, "Watching for Perception", FOLD)
        desk.evaluate("() => { location.hash = 'dm-deck'; }")
        desk.wait_for_selector("main [data-rendered='dm-deck'] button:visible")
        total = self.roll(phone, "Perception")
        self.heard_all(desk)
        desk.evaluate("() => { location.hash = 'dm-stage'; }")
        self.shows(desk, f"{total} ", f"{FOLD}[open] li[data-hero='kim']")

    def test_the_chances_before_it_is_asked(self):
        desk = self.desk()
        desk.select_option(f"{FOLD} [data-keep='party:check:what']", "s:stealth")
        # Ada +5 and Kim +1 against 15: eleven faces of twenty, and seven.
        rows = lambda: desk.locator(f"{FOLD} tr[data-hero]").all_inner_texts()               # noqa: E731
        self.assertEqual([re.sub(r"\s+", " ", x).strip() for x in rows()],
                         ["Ada Reed +5 55% about even", "Kim Ironhand +1 35% unlikely"])
        self.assertIn("(1 of 2): 71% likely", desk.inner_text(f"{FOLD} [data-group]"))       # 1 - 0.65 * 0.45
        self.assertIn("best 30%, worst 10%", desk.inner_text(f"{FOLD} button:has-text('Hard, DC 20')"))
        desk.click(f"{FOLD} button:has-text('Hard, DC 20')")
        self.assertEqual(desk.input_value(f"{FOLD} [data-keep='party:check:dc']"), "20")
        self.assertIn("30%", rows()[0])
        self.assertEqual(desk.get_attribute(f"{FOLD} button:has-text('Hard, DC 20')", "aria-pressed"), "true")
        desk.fill(f"{FOLD} [data-keep='party:check:dc']", "x")
        self.shows(desk, "Type a DC", FOLD)
        desk.fill(f"{FOLD} [data-keep='party:check:dc']", "10")
        # Only the rogue has the tool. The other tries with bare Dexterity, and it is said.
        desk.select_option(f"{FOLD} [data-keep='party:check:what']", "t:Thieves' Tools")
        self.assertRegex(rows()[1], r"not proficient with the tool[\s\S]*\+1\s+60%")
        self.assertRegex(rows()[0], r"\+5\s+80%")
        desk.select_option(f"{FOLD} [data-keep='party:check:skill']", "sleight of hand")
        self.assertRegex(rows()[0], r"Sleight of Hand too[\s\S]*\+5\s+96%")
        desk.select_option(f"{FOLD} [data-keep='party:check:ability']", "int")
        self.assertRegex(rows()[0], r"\+3\s+91%")
        desk.click(f"{FOLD} button[aria-label='Kim Ironhand tries']")
        self.assertEqual(len(rows()), 1)
        desk.click(f"{FOLD} button[aria-label='Kim Ironhand tries']")
        # The curve, with its numbers, and it stays open when the Stage is drawn again.
        desk.click(f"{FOLD} summary:text-is('The curve')")
        desk.wait_for_selector(f"{FOLD} figure[data-chart='lines']")
        self.hit("kim", 11)
        self.until(desk, "() => document.querySelector('.party-now').innerText.includes('11/28')")
        table = desk.locator(f"{FOLD} figure table tr").all_text_contents()
        self.assertEqual(len(table), 27)
        self.assertTrue(table[0].startswith("DC") and table[1].startswith("5") and table[-1].startswith("30"), table)
        self.assertEqual(desk.locator("main input[type=number]").evaluate_all("(l) => l.filter((n) => n.closest('.party')).length"), 0)
        # Another passive score, of any skill.
        self.assertIn("Ada Reed 15, Kim Ironhand 11", desk.inner_text(".party"))
        desk.select_option("[data-keep='party:passive']", "athletics")
        self.assertIn("Ada Reed 9, Kim Ironhand 13", desk.inner_text(".party"))
        self.assertEqual(desk.crashed, [])

    def test_the_ladder_and_the_table_take_the_better_ability_for_each_dc(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "barbarian", "subclass": None, "level": 4}],
                                 "abilities": {"str": 12, "dex": 20, "con": 12, "int": 10, "wis": 10, "cha": 10},
                                 "skills": ["stealth"], "toggles": {"rage": "raging"}})
        desk = self.desk()
        desk.select_option(f"{FOLD} [data-keep='party:check:what']", "s:stealth")
        desk.fill(f"{FOLD} [data-keep='party:check:dc']", "15")
        row = lambda: re.sub(r"\s+", " ", desk.inner_text(f"{FOLD} tr[data-hero='kim']"))        # noqa: E731
        self.assertRegex(row(), r"with Strength \+3 70%")
        self.assertIn("best 15%, worst 5%", desk.inner_text(f"{FOLD} button:has-text('DC 25')"))
        desk.fill(f"{FOLD} [data-keep='party:check:dc']", "25")
        self.assertRegex(row(), r"\+7 15%")
        self.assertNotIn("Strength", row())
        desk.click(f"{FOLD} summary:text-is('The curve')")
        desk.wait_for_selector(f"{FOLD} figure[data-chart='lines']")
        self.assertRegex(desk.locator(f"{FOLD} figure table tr").nth(21).text_content(), r"^25515")          # DC 25: Ada 5, Kim 15

    def test_the_players_party_screen_has_none_of_it(self):
        phone = self.opened("table", self.kim, "player")
        self.press(phone, "Everyone's numbers")
        phone.wait_for_selector(".party-now")
        self.assertEqual(phone.locator(".party select, .party [data-keep^='party:check'], .party [data-keep='party:passive']").count(), 0)
        self.assertNotIn("A check", phone.inner_text(".party"))

    def test_a_foes_skills_are_rolled_for_the_dm_alone(self):
        desk, phone = self.opened("dm-stage", self.dm, "dm"), self.opened("table", self.kim, "player")
        desk.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          const list = await (await fetch('/data/compendium/monsters.json')).json();
          r.addMonsters((list.monsters || list).find((m) => m.id === 'goblin-boss'), 1); location.hash = 'dm-deck'; }""")
        desk.wait_for_selector("main [data-rendered='dm-deck'] button:visible")
        desk.evaluate("() => { location.hash = 'dm-stage'; }")
        desk.wait_for_selector("main [data-rendered='dm-stage'] .combatant")
        desk.click(".combatant button:text-is('More')")
        self.shows(desk, "Passive Perception 9", ".c-skills")
        self.heard_all(desk)
        before = (self.sandbox.data / "events.jsonl").read_text(encoding="utf-8") if (self.sandbox.data / "events.jsonl").exists() else ""
        desk.click(".c-skills button:has-text('Stealth +6')")
        self.shows(desk, "Only you see it.", ".c-more")
        said = desk.inner_text(".c-more .behind-list li")
        total, die = map(int, re.search(r"^(\d+) Stealth: d20 (\d+) \+6", said).groups())
        self.assertEqual(total, die + 6)
        self.press(desk, "Another skill", ".c-skills")
        desk.click("button:text-is('Athletics +0')")
        self.shows(desk, "Athletics: d20", ".c-more")
        self.heard_all(phone)
        path = self.sandbox.data / "events.jsonl"
        self.assertEqual(path.read_text(encoding="utf-8") if path.exists() else "", before, "the Story was told")
        for words in self.reached(phone) + [phone.inner_text("body")]:
            self.assertNotRegex(words, r"Stealth: d20|Athletics: d20|Passive Perception")
        current = self.disk("encounters", "current")
        self.assertFalse({"skill", "skills", "checks"} & {k for c in current["combatants"] for k in c})
        self.assertEqual(desk.crashed + phone.crashed, [])


if __name__ == "__main__":
    unittest.main()
