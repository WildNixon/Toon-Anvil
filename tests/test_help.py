"""Help (3.13): one hero lends another advantage on one check, with a skill the helper has.

The server is asked over its own door, the sums are asked of the shipped
modules, and two phones play it at a table.
"""
from __future__ import annotations

import json
import os
import unittest

import tests.test_v37_given as given
import tests.test_words as words
from tests import _phone_pack as pack
from tests._harness import serve
from tests.doors import check_page, hero_page, hub
import giving
from tests.test_checks_sheet import CARDS, FALL
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class TheDoor(given.Table):
    def setUp(self):
        super().setUp()
        self.change("ann", token=self.dm, skills=["Stealth", "arcana"], background="acolyte")
        self.change("cid", token=self.dm, skills=["sleight of hand"], background="")

    def help(self, by, to, skill="stealth", **more):
        return self.give(by, "help", to, choice=skill, **more)

    def test_only_with_a_skill_the_helper_has(self):
        self.help("ann", "bob")
        (one,) = self.disk("characters", "bob")["effects"]
        self.assertEqual((one["name"], one["group"], one["from"]["hero"], one["rules"]), ("Help: Stealth", "help:stealth", "ann", [
            {"type": "advantage_rule", "mode": "advantage", "on": "Stealth checks", "next": True}]))
        self.help("ann", "bob", "religion")                       # the acolyte's
        self.help("cid", "bob", "sleight-of-hand")
        for skill, words_ in (("athletics", "not proficient"), ("nature", "not proficient"), ("thieves-tools", "not proficient")):
            self.assertIn(words_, self.help("ann", "bob", skill, want=400)["error"])
        for skill in (None, "", ["stealth"], {"a": 1}, 7):
            self.help("ann", "bob", skill, want=400)
        # What the DM allows is the DM's to say.
        self.help("cid", "bob", "athletics", token=self.dm)

    def test_what_else_is_refused(self):
        self.help("ann", "ann", want=400)
        self.help("ann", "bob", time={"minutes": 600}, want=403)
        self.help("ann", "bob", token=self.seats["cid"], want=403)
        self.give("ann", "help", "bob", "cid", choice="stealth", want=400)
        self.give("ann", None, "bob", own={"name": "Help", "rules": []}, want=403)
        # Neither can the DM's own effect be for one roll, nor a player's page write one.
        self.give(None, None, "bob", token=self.dm, own={"name": "Odd", "rules": [
            {"type": "advantage_rule", "mode": "advantage", "on": "Stealth checks", "next": True}]})
        self.assertNotIn("next", self.disk("characters", "bob")["effects"][0]["rules"][0])
        self.change("bob", want=403, effects=[{"id": "x", "key": "help", "name": "Help: Stealth", "rules": []}])
        self.send("/api/table/giving", {"open": False}, self.dm)
        self.help("ann", "bob", want=403)

    def test_a_skill_that_something_worn_gives(self):
        ring = {"id": "r", "name": "Ring of Ages", "equipped": True, "effects": [
            {"type": "proficiency", "kind": "skill", "values": ["history"]}, {"type": "skill_bonus", "skills": ["nature"], "value": 5}]}
        self.change("cid", token=self.dm, inventory=[{**ring, "equipped": False}])
        self.help("cid", "bob", "history", want=400)
        self.change("cid", token=self.dm, inventory=[ring])
        self.help("cid", "bob", "history")
        self.help("cid", "bob", "nature", want=400)               # a bonus is no proficiency

    def test_a_skill_that_was_picked_or_is_homebrew(self):
        self.help("cid", "bob", "history", want=400)
        self.change("cid", token=self.dm, choices={"skilled-1": "history"})
        self.help("cid", "bob", "history")
        self.sandbox.write_record("homebrew", "hb-sage", {"id": "hb-sage", "kind": "background", "name": "Sage of Ys",
                                                          "skillProficiencies": "Animal Handling and Nature"})
        self.help("cid", "bob", "animal-handling", want=400)
        self.change("cid", token=self.dm, background="hb-sage")
        self.help("cid", "bob", "animal-handling")

    def test_it_ends_at_the_start_of_the_helpers_next_turn(self):
        self.fight()                                              # it is Ann's turn, and Bob is next
        self.help("ann", "bob")
        self.fight(turn=2)
        self.fight(round_=2, turn=0)
        self.assertEqual(self.on("bob"), ["Help: Stealth"])
        self.fight(round_=2, turn=1)
        self.assertEqual(self.on("bob"), [])
        self.fight(round_=2, turn=0)                              # a turn taken back
        self.assertEqual(self.on("bob"), ["Help: Stealth"])
        self.fight(round_=2, turn=0, started=False, combatants=[])
        self.assertEqual(self.on("bob", every=True), [])

    def test_given_before_the_fight_it_ends_in_it(self):
        self.help("ann", "bob")
        self.assertNotIn("ends", self.disk("characters", "bob")["effects"][0])
        self.fight(turn=0)
        self.assertEqual(self.on("bob"), ["Help: Stealth"])
        self.fight(turn=1)
        self.assertEqual(self.on("bob"), [])

    def test_a_hero_helps_one_at_a_time_and_two_may_help_one(self):
        self.help("ann", "cid")
        self.help("ann", "bob")
        self.assertEqual((self.on("cid"), self.on("bob")), ([], ["Help: Stealth"]))
        self.help("ann", "bob", "arcana")                         # the same helper has changed her mind
        self.help("cid", "bob", "sleight-of-hand")
        self.assertEqual(self.on("bob"), ["Help: Arcana", "Help: Sleight of Hand"])
        self.assertEqual(len(giving.counting(self.disk("characters", "bob")["effects"])), 2)

    def test_it_is_used_up_once_and_the_story_says_so(self):
        self.help("ann", "bob")
        use = {"do": "use", "on": {"hero": "bob"}, "effect": self.disk("characters", "bob")["effects"][0]["id"]}
        self.send("/api/give", {**use, "act": "use-000001"}, self.seats["cid"], 403)
        self.send("/api/give", {**use, "act": "use-000002"}, self.seats["bob"])
        self.send("/api/give", {**use, "act": "use-000003"}, self.seats["bob"], 409)
        self.assertEqual(self.on("bob", every=True), [])
        ended = [json.loads(x)["payload"] for x in serve.EVENT_LOG.read_text("utf-8").splitlines() if '"effect_ended"' in x]
        self.assertEqual(ended, [{"name": "Help: Stealth", "from": "Ann", "why": "used"}])

    def test_a_new_day_ends_it(self):
        self.help("ann", "bob")
        e = {**self.disk("characters", "bob")["effects"][0], "day": 3}
        self.assertEqual([len(giving.settle([e], "hero:bob", None, {}.get, day=d)[1]) for d in (3, 4)], [0, 1])


START = """
const { derive } = await import(app + 'core/derive.js');
const g = await import(app + 'core/giving.js');
const list = await g.catalogue();
const sources = { equipment: await read('compendium/equipment.json'), srdEffects: await read('srd-effects.json'), homebrew: [] };
for (const n of ['classes', 'species', 'backgrounds', 'feats']) sources[n] = await read(`compendium/${n}.json`);
const help = (id, skill, more) => ({ ...g.fromList('help', list.help, { choice: skill }), id, at: '2026-01-01T00:00:00Z', from: { name: 'Ann', hero: 'ann' }, ...more });
const hero = (effects, more) => ({ id: 'kim', name: 'Kim', classes: [{ class: 'rogue', level: 3 }], abilities: { str: 10, dex: 14, con: 10, int: 10, wis: 10, cha: 10 },
  skills: ['stealth', 'sleight of hand'], effects, ...more });
const say = (x) => console.log(JSON.stringify(x));
"""


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class TheSums(unittest.TestCase):
    def test_it_is_in_every_check_with_the_skill_and_in_no_other(self):
        got = ask(START + """
const d = derive(hero([help('a', 'stealth'), help('b', 'stealth', { from: { name: 'Bob', hero: 'bob' } }), help('c', 'sleight-of-hand')]), sources);
const see = (x) => [x.advantage, (x.next || []).map((n) => n.id)];
say([see(d.skills.stealth), see(d.checkFor({ skill: 'stealth', ability: 'str' })), see(d.checkFor({ skill: 'sleight of hand' })),
  see(d.checkFor({ tool: "Thieves' Tools", skill: 'sleight of hand' })), see(d.checkFor({ tool: "Thieves' Tools" })), see(d.skills.perception),
  see(d.checkFor({ ability: 'dex' })), see(d.checks.dex), see(d.saves.dex), Boolean(d.initiativeAdvantage)]);""")
        both, one, none = [True, ["a", "b"]], [True, ["c"]], [False, []]
        self.assertEqual(got, [both, both, one, one, none, none, none, none, none, False])

    def test_a_passive_score_does_not_move(self):
        got = ask(START + """
const at = (effects, more) => derive(hero(effects, more), sources).skills.stealth;
const real = { id: 'f', name: 'A boon', effects: [{ type: 'advantage_rule', on: 'Stealth checks', mode: 'advantage' }] };
say([at([]), at([help('a', 'stealth')]), at([], { customFeatures: [real] }), at([help('a', 'stealth')], { customFeatures: [real] }),
  at([help('a', 'stealth')], { conditions: ['Poisoned'] })].map((s) => [s.passive - s.mod, s.advantage, s.disadvantage]));""")
        self.assertEqual(got, [[10, False, False], [10, True, False], [15, True, False], [15, True, False], [5, True, True]])

    def test_a_hero_without_one_is_as_before_and_an_odd_one_stops_nothing(self):
        got = ask(START + """
const plain = derive(hero(undefined), sources);
const odd = [{ id: 'x' }, { id: 'y', rules: [{ type: 'advantage_rule', next: true }] }, { id: 'z', rules: 7 }, 5, null,
  help('o', 'stealth', { over: { why: 'time' } })];
say([JSON.stringify(plain.skills).includes('next'), JSON.stringify(derive(hero(odd), sources).skills) === JSON.stringify(plain.skills)]);""")
        self.assertEqual(got, [False, True])

    def test_the_server_believes_what_every_sheet_says(self):
        """What the page offers, the server takes: every skill of a forged hero, with each skill the rules let them pick."""
        got = ask(START + """
const { forgeParty } = await import(app + 'core/pregen.js');
const { SKILLS } = await import(app + 'core/rules2024.js');
const { setChoice } = await import(app + 'core/derive.js');
const out = [];
for (const seed of [1, 2, 3]) for (let h of [].concat(forgeParty(8, sources, seed)).map((x) => x.character || x)) {
  h = structuredClone(h);
  for (let i = 0; i < 12; i++) { const c = derive(h, sources).choices.find((x) => !x.value && x.options.length); if (!c) break;
    const o = c.options.at(-1); h = setChoice(h, c, o.key ?? o.value ?? o); }
  const d = derive(h, sources);
  out.push([h, Object.keys(SKILLS).filter((s) => d.skills[s].proficient || d.skills[s].expertise)]);
}
say(out);""")
        self.assertEqual(len(got), 24)
        for who, skills in got:
            self.assertGreater(len(skills), 2)
            for s in skills:
                self.assertTrue(giving.may_know(who, s.replace(" ", "-")), (who["name"], s))
        self.assertGreater(sum(not giving.may_know(who, s) for who, _ in got for s in ("history", "medicine", "survival", "nature")), 30)


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class WithATool(unittest.TestCase):
    """Help "with the chosen skill or tool" (SRD 5.2.1, Help): the tool's own check, with a skill beside it or not."""

    KIT = "{ customFeatures: [{ id: 'f', name: 'Trained', effects: [{ type: 'proficiency', kind: 'tool', values: ['Disguise Kit'] }] }] }"

    def test_it_is_in_that_tools_check_and_in_no_other(self):
        got = ask(START + """
const d = derive(hero([help('t', 'tool-thieves-tools')], %s), sources);
const see = (x) => [x.advantage, (x.next || []).map((n) => n.id), x.tilt.up];
say([see(d.checkFor({ tool: "Thieves' Tools" })), see(d.checkFor({ tool: "Thieves' Tools", ability: 'int' })),
  see(d.checkFor({ tool: 'Disguise Kit' })), see(d.skills['sleight of hand']), see(d.skills.stealth),
  see(d.checkFor({ ability: 'dex' })), see(d.checks.dex), see(d.saves.dex), Boolean(d.initiativeAdvantage),
  d.checkFor({ tool: "Thieves' Tools" }).passive - d.checkFor({ tool: "Thieves' Tools" }).mod]);""" % self.KIT)
        one, none = [True, ["t"], ["Help: Thieves' Tools"]], [False, [], []]
        self.assertEqual(got, [one, one, none, none, none, none, none, none, False, 10])

    def test_a_tool_with_a_skill_takes_a_help_for_either(self):
        got = ask(START + """
const d = derive(hero([help('t', 'tool-thieves-tools'), help('s', 'sleight-of-hand')]), sources);
const see = (x) => [x.advantage, (x.next || []).map((n) => n.id)];
say([see(d.checkFor({ tool: "Thieves' Tools", skill: 'sleight of hand' })), see(d.checkFor({ tool: "Thieves' Tools" })),
  see(d.skills['sleight of hand']), see(d.checkFor({ tool: "Thieves' Tools", skill: 'stealth' }))]);""")
        self.assertEqual(got, [[True, ["t", "s"]], [True, ["t"]], [True, ["s"]], [True, ["t"]]])

    def test_an_ally_who_is_not_proficient_with_the_tool_is_helped_all_the_same(self):
        """ "That ally has Advantage on the next ability check they make with the chosen
        skill or tool" (SRD 5.2.1, Help). Only the helper needs the proficiency."""
        got = ask(START + """
const { heroCheck } = await import(app + 'core/checks.js');
const equipment = sources.equipment;
const locks = { skill: null, tool: "Thieves' Tools", ability: '', save: null };
const see = (at) => [at.lacks, at.own.advantage, (at.own.next || []).map((n) => n.id), at.own.tilt.up, at.own.proficient, at.own.label, at.own.tool];
const fighter = { classes: [{ class: 'fighter', level: 3 }] };          // a rogue is proficient with them
const helped = derive(hero([help('t', 'tool-thieves-tools')], fighter), sources);
const plain = derive(hero([], fighter), sources);
const other = derive(hero([help('k', 'tool-disguise-kit')], fighter), sources);
say([see(heroCheck(helped, locks, equipment, 15)), see(heroCheck(plain, locks, equipment, 15)), see(heroCheck(other, locks, equipment, 15)),
  heroCheck(helped, locks, equipment).own.mod - heroCheck(plain, locks, equipment).own.mod,
  see(heroCheck(helped, { ...locks, skill: 'stealth' }, equipment)),
  // Asked without the tool, it is no check with that tool: the sheet's own rolls are as they were.
  helped.checkFor({ tool: "Thieves' Tools" }), helped.checkFor({ ability: 'dex' }).advantage, helped.skills.stealth.advantage,
  // No proficiency, so nothing of Reliable Talent and no passive +5 from a Help.
  heroCheck(helped, locks, equipment).own.passive - heroCheck(plain, locks, equipment).own.passive]);""")
        yes = [True, True, ["t"], ["Help: Thieves' Tools"], False, "Dexterity check", None]
        no = [True, False, [], [], False, "Dexterity check", None]
        self.assertEqual(got[:4], [yes, no, no, 0])
        self.assertEqual(got[4][:5], [True, True, ["t"], ["Help: Thieves' Tools"], True])
        self.assertEqual(got[5:], [None, False, False, 0])

    def test_words_alone_name_no_tool(self):
        """Only the rule's own `tool` counts. A sentence somebody typed does not begin to change rolls."""
        got = ask(START + """
const typed = { id: 'f', name: 'A knack', effects: [{ type: 'advantage_rule', on: "Thieves' Tools checks", mode: 'advantage' }] };
const d = derive(hero([], { customFeatures: [typed] }), sources);
const { readRolls, keysOf } = await import(app + 'core/tilts.js');
say([d.checkFor({ tool: "Thieves' Tools" }).advantage, readRolls("Thieves' Tools checks"),
  keysOf({ on: "Thieves' Tools checks", tool: 'thieves-tools' }), keysOf({ on: 'Stealth checks' })]);""")
        self.assertEqual(got, [False, None, ["check:tool:thieves-tools"], ["check:stealth"]])


class TwoPhones(Screens):
    def setUp(self):
        super().setUp()
        self.keep("characters", {**hero("ann", "Ann Reed"), "skills": ["stealth", "persuasion"], "background": "", "campaignId": "c"})
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "skills": ["athletics"], "campaignId": "c"})

    def at_table(self):
        self.host()
        ann, kim = self.seat("Ann", "ann"), self.seat("Kim", "kim")
        phone = self.page(token=ann, role="player", last="ann")
        phone.goto(f"{self.base}/#sheet")
        self.checks(phone, "Tools")
        phone.wait_for_selector("[data-keep='check:help']")
        return phone, self.open("sheet", token=kim)

    def lend(self, by, to, skill="stealth", act="act-help-0001"):
        out = self.post("/api/give", {"act": act, "do": "give", "key": "help", "by": by, "to": [{"hero": to}], "choice": skill})
        self.assertEqual(out.status, 200, out.body)

    def has(self, hid="kim"):
        return [e["name"] for e in self.disk("characters", hid).get("effects") or []]

    def rolled(self):
        return [(e["payload"]["label"], e["payload"]["advantage"], e["payload"]["faces"]) for e in self.story("roll")]

    def checks(self, page, which="Skills"):
        hero_page(page, "checks")
        check_page(page, which)

    def skill(self, page, name):
        return page.locator("button.skill", has_text=name)

    def ready(self, page, name):
        """The sheet that makes a skill ready. Its button rolls."""
        self.checks(page)
        self.skill(page, name).click()
        return page.locator(".action-sheet .f-main")

    def tool(self, page, name="Thieves' Tools"):
        self.checks(page, "Tools")
        fold = page.locator(f"details[data-keep=\"tool:{name}\"]")
        if not fold.evaluate("(d) => d.open"):
            fold.locator("summary").first.click()
        fold.locator(".tool-roll button").click()
        return page.locator(".action-sheet .f-main")

    def on_them(self, page):
        """Where what lies on a hero stands."""
        hero_page(page, "defences")

    def fall(self, page, *faces):
        page.evaluate(FALL, list(faces))

    def test_from_one_phone_to_the_next_check_on_another(self):
        ann, kim = self.at_table()
        ann.click("[data-keep='check:help']")
        sheet = ann.locator("dialog[open], .sheet-card, [role='dialog']").last
        self.shows(ann, "at the start of your next turn")
        self.assertEqual(ann.locator("label:has-text('With which skill?') option").all_inner_texts(), ["Persuasion", "Stealth"])
        ann.select_option("label:has-text('With which skill?') select", "stealth")
        if os.environ.get("HELP_SHOTS"):
            for w in (360, 1300):
                ann.set_viewport_size({"width": w, "height": 844})
                ann.screenshot(path=f"{os.environ['HELP_SHOTS']}/give-{w}.png")
        ann.set_viewport_size({"width": 360, "height": 780})
        small = sheet.evaluate("""(s) => [...s.querySelectorAll('button, select, label.give-one')].filter((n) => { const r = n.getBoundingClientRect();
          return r.width && r.height < 44; }).map((n) => n.outerHTML.slice(0, 90))""")
        self.assertEqual(small, [])
        self.assertLessEqual(ann.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        if not ann.locator(".give-who input").first.is_checked():
            ann.locator(".give-who label", has_text="Kim").click()
        self.assertNotIn("Ann", ann.inner_text(".give-who"))
        ann.click("button:text-is('Give it')")
        self.on_them(kim)
        self.shows(kim, "Help: Stealth", ".effects")
        self.shows(kim, "from Ann Reed", ".effects")
        self.shows(kim, "for 10 minutes", ".effects")
        self.checks(kim)
        self.shows(kim, "advantage", "main .f-checks")
        self.assertIn("advantage", self.skill(kim, "Stealth").inner_text())
        if os.environ.get("HELP_SHOTS"):
            kim.screenshot(path=f"{os.environ['HELP_SHOTS']}/kim.png")
        # Another check leaves it, and so does a save.
        self.fall(kim, 11, 8, 4, 17, 3)
        self.ready(kim, "Athletics").click()
        self.came(lambda: len(self.rolled()), 1)
        self.checks(kim, "Saves")
        kim.locator(".ability-save").first.click()
        kim.click(".action-sheet .f-main")
        self.came(lambda: len(self.rolled()), 2)
        self.assertEqual(self.has(), ["Help: Stealth"])
        # Two presses are one roll: it is used up, and then two dice fall.
        go = self.ready(kim, "Stealth")
        self.shows(kim, "Advantage: Help: Stealth", ".action-sheet")
        go.evaluate("(b) => { b.click(); b.click(); }")
        self.shows(kim, "Help: Stealth", CARDS)
        self.came(lambda: self.rolled()[2:], [("Stealth", True, [4, 17])])
        self.assertEqual(self.has(), [])
        self.on_them(kim)
        self.until(kim, "() => !document.querySelector('main .effects')")
        self.ready(kim, "Stealth").click()
        self.came(lambda: self.rolled()[3:], [("Stealth", False, [3])])
        self.assertEqual([e["payload"]["why"] for e in self.story("effect_ended")], ["used"])
        self.assertEqual(kim.crashed, [])

    def test_help_with_a_tool_is_for_the_check_with_that_tool(self):
        rogue = {"classes": [{"class": "rogue", "subclass": None, "level": 3}], "background": "", "campaignId": "c"}
        self.keep("characters", {**hero("ann", "Ann Reed"), **rogue, "skills": ["stealth"]})
        self.keep("characters", {**hero("kim", "Kim Ironhand"), **rogue, "skills": ["sleight of hand"]})
        ann, kim = self.at_table()
        ann.click("[data-keep='check:help']")
        self.shows(ann, "Help with a tool is for a check made with that tool.")
        asked = "label:has-text('With which skill or tool?')"
        self.assertEqual(ann.locator(f"{asked} optgroup").evaluate_all("(gs) => gs.map((g) => [g.label, [...g.children].map((o) => o.textContent)])"),
                         [["Skills", ["Stealth"]], ["Tools", ["Thieves' Tools"]]])
        ann.select_option(f"{asked} select", "tool-thieves-tools")
        self.shows(ann, "Advantage on your next check with Thieves' Tools. That uses it up.")
        if not ann.locator(".give-who input").first.is_checked():
            ann.locator(".give-who label", has_text="Kim").click()
        ann.click("button:text-is('Give it')")
        self.on_them(kim)
        self.shows(kim, "Help: Thieves' Tools", ".effects")
        # A skill alone is another check, and leaves it.
        self.fall(kim, 11, 4, 17, 3)
        self.ready(kim, "Sleight of hand").click()
        self.came(lambda: len(self.rolled()), 1)
        self.assertEqual(self.has(), ["Help: Thieves' Tools"])
        go = self.tool(kim)
        self.shows(kim, "Advantage: Help: Thieves' Tools", ".action-sheet")
        go.click()
        self.came(lambda: self.rolled()[1:], [("Thieves' Tools", True, [4, 17])])
        self.came(self.has, [])
        self.on_them(kim)
        self.until(kim, "() => !document.querySelector('main .effects')")
        self.tool(kim).click()
        self.came(lambda: self.rolled()[2:], [("Thieves' Tools", False, [3])])
        self.assertEqual(ann.crashed if hasattr(ann, "crashed") else [], [])
        self.assertEqual(kim.crashed, [])

    def test_nothing_to_help_with_is_said_in_plain_words(self):
        self.keep("characters", {**hero("ann", "Ann Reed"), "skills": [], "background": "", "campaignId": "c"})
        ann, _ = self.at_table()
        ann.evaluate("""() => { window.said = []; new MutationObserver(() => { const t = document.querySelector('#toast');
          if (t && !t.hidden) window.said.push(t.innerText.trim()); }).observe(document.querySelector('#toast'), { childList: true, subtree: true, attributes: true, characterData: true }); }""")
        ann.click("[data-keep='check:help']")
        self.until(ann, "() => window.said.some((s) => s.includes('You can only help with a skill or tool you are proficient in'))")

    def test_another_hero_picked_up_meanwhile_does_not_get_the_roll(self):
        kim = self.open("sheet")
        self.lend("ann", "kim")
        self.on_them(kim)
        self.until(kim, "async () => { await (await import('/core/hand.js')).readHeroes(); return document.querySelector('main .effects'); }")
        held = []
        kim.route("**/api/give", lambda r: held.append(r))
        self.fall(kim, 4, 17)
        self.ready(kim, "Stealth").click()
        for _ in range(100):
            if held:
                break
            kim.wait_for_timeout(50)
        kim.evaluate("async () => { await (await import('/app.js')).selectCharacter('ann'); }")
        hub(kim)
        self.shows(kim, "Ann Reed", "main")
        held[0].continue_()
        self.shows(kim, "Stealth", CARDS)
        self.came(lambda: [e["characterId"] for e in self.story("roll")], ["kim"])
        self.came(lambda: [e["characterId"] for e in self.story("journal")], ["kim"])
        self.assertEqual(kim.locator(f"{CARDS} button:visible").count(), 0)

    def test_no_answer_rolls_nothing_and_one_that_had_ended_gives_nothing(self):
        kim = self.open("sheet")
        self.lend("ann", "kim")
        self.on_them(kim)
        self.until(kim, "async () => { await (await import('/core/hand.js')).readHeroes(); return document.querySelector('main .effects'); }")
        self.cut(kim)
        self.fall(kim, 6)
        self.ready(kim, "Stealth").click()
        kim.click("button:text-is('Cancel')")
        self.told(kim, "Not rolled")
        self.assertEqual((self.rolled(), self.has()), ([], ["Help: Stealth"]))
        self.assertEqual(kim.locator(CARDS).count(), 0)
        self.mend(kim)
        # Taken off elsewhere, and this page has not heard.
        rec = self.disk("characters", "kim")
        self.keep("characters", {**rec, "effects": []})
        self.ready(kim, "Stealth").click()
        self.came(self.rolled, [("Stealth", False, [6])])

    def test_a_list_read_too_early_does_not_hide_it(self):
        """The hero is read after the list of heroes. What is laid between the two is in both."""
        page = self.open("sheet")
        early = self.get("/api/characters").body
        page.route("**/api/characters", lambda r: r.fulfill(json=early) if r.request.method == "GET" else r.continue_())
        self.lend("ann", "kim")
        self.until(page, """async () => { const s = (await import('/core/store.js')).getState();
          return s.character.effects?.length === 1 && s.characters.find((c) => c.id === 'kim').effects?.length === 1; }""")
        self.assertEqual(page.crashed, [])

    def test_ten_minutes_end_it_where_no_turn_does(self):
        self.lend("ann", "kim")
        page = self.page(role="player", last="kim")
        # A minute is a tenth of a second here.
        page.add_init_script("{ const real = window.setTimeout; window.setTimeout = (f, ms, ...a) => { if (ms >= 60000) (window.long ??= []).push(ms); return real(f, ms >= 60000 ? ms / 600 : ms, ...a); }; }")
        page.goto(f"{self.base}/#sheet")
        self.on_them(page)
        self.shows(page, "Help: Stealth", ".effects")
        self.assertGreater(page.evaluate("() => Math.max(...window.long)"), 9 * 60000)
        self.came(self.has, [])
        self.until(page, "() => !document.querySelector('main .effects')")
        # A phone whose clock is far ahead still leaves it a minute.
        # It is laid and dated while the page is away, or the page would count from the day it was laid.
        page.goto("about:blank")
        self.lend("ann", "kim", act="act-help-0002")
        rec = self.disk("characters", "kim")
        rec["effects"][0]["at"] = "2020-01-01T00:00:00Z"
        self.keep("characters", rec)
        page.goto(f"{self.base}/#sheet")
        self.on_them(page)
        self.came(self.has, [])
        self.assertIn(60000, page.evaluate("() => window.long"))

    def test_haggling_uses_it_up_too(self):
        self.lend("ann", "kim", "persuasion")
        page = self.open("shop")
        pack.shop(page)
        pack.haggle(page)
        way = page.locator("[data-way='persuasion']")
        way.wait_for()
        self.assertIn("with advantage", way.inner_text())
        self.fall(page, 5, 9)
        way.click()
        self.shows(page, "Help: Persuasion", CARDS)
        self.assertEqual(self.has(), [])
        self.came(lambda: [e["payload"]["roll"] for e in self.story("haggle")], [9])
        self.assertEqual(page.crashed, [])

    def test_reliable_talent_is_in_the_shop_too(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "rogue", "subclass": None, "level": 7}],
                                 "abilities": {"str": 10, "dex": 14, "con": 12, "int": 10, "wis": 10, "cha": 14}, "skills": ["persuasion"], "campaignId": "c"})
        page = self.open("shop")
        pack.shop(page)
        pack.haggle(page)
        way = page.locator("[data-way='persuasion']")
        way.wait_for()
        self.fall(page, 2)
        way.click()
        self.shows(page, "2 counts as 10: Reliable Talent", CARDS)
        # 10 and 5 meet the 15, and the price comes down by five and one for each five on the die that counts.
        self.came(lambda: [(e["payload"]["roll"], e["payload"]["success"], e["payload"]["attitude"]) for e in self.story("haggle")], [(15, True, 7)])

    def test_one_hero_alone_is_offered_nothing(self):
        (self.sandbox.data / "characters" / "ann.json").unlink()
        page = self.open("sheet")
        self.checks(page, "Tools")
        page.wait_for_selector("main .f-checks-page")
        self.assertEqual(page.locator("[data-keep='check:help']").count(), 0)


if __name__ == "__main__":
    unittest.main()
