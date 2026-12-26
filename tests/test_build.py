"""Making a hero: what a choice does, the steps, and the rules that hold.

The first half asks the rules themselves, in the page and without a screen.
The second half goes through Build as somebody with a phone does, 360 px wide
and one step at a time.
"""

from __future__ import annotations

import tests.test_link as link
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = link.setUpModule, link.tearDownModule

# What every question below starts from: the rules, and one of each ready hero.
START = """async (ask) => {
  const { derive, setChoice } = await import('/core/derive.js');
  const moved = await import('/core/moved.js'), levelup = await import('/core/levelup.js');
  const rules = await import('/core/rules2024.js'), odds = await import('/core/odds.js');
  const formula = await import('/core/formula.js'), back = await import('/core/buildback.js');
  const { RECIPES, forgeHero } = await import('/core/pregen.js');
  const { compendia, dataFile } = await import('/core/db.js');
  const src = { ...await compendia('classes', 'species', 'backgrounds', 'feats', 'equipment', 'spells', 'monsters'),
    srdEffects: await dataFile('srd-effects.json'), homebrew: [] };
  const ready = (id) => forgeHero(id, src, id, 1);
  const by = (id) => src.classes.find((c) => c.id === id);
  return await (new Function('$', `return (${ask})($)`))({ derive, setChoice, moved, levelup, rules, odds, formula, back,
    RECIPES, src, ready, by, dataFile });
}"""


class Rules(Screens):
    def ask(self, words):
        page = self.open("settings")
        out = page.evaluate(START, words)
        self.assertEqual(page.crashed, [])
        return out

    def test_one_more_dexterity(self):
        """The rogue's whole cascade, the armoured fighter's, and a point that changes no modifier."""
        out = self.ask("""({ moved, src, ready }) => {
          const names = (id, to) => { const c = ready(id);
            return moved.preview(c, (x) => moved.setScore(x, 'dex', to), src).rows.map((r) => r.name); };
          const rogue = ready('shadow').abilities.dex;      // 15, and 2 from the background: 17
          return { even: names('shadow', rogue + 1), odd: names('shadow', rogue - 1), mail: names('vanguard', 14),
            words: moved.movedWords(moved.preview(ready('shadow'), (x) => moved.setScore(x, 'dex', rogue + 1), src).rows) };
        }""")
        self.assertEqual(sorted(out["even"]), sorted([
            "Dexterity", "AC", "Initiative", "Dexterity save", "Acrobatics", "Sleight of hand", "Stealth",
            "Shortsword to hit", "Shortsword damage"]))
        self.assertEqual(out["odd"], ["Dexterity"])
        self.assertNotIn("AC", out["mail"])
        self.assertIn("Stealth", out["mail"])
        self.assertTrue(out["words"].startswith("Dexterity 17 to 18: AC 14 to 15"), out["words"])

    def test_a_promise_is_kept(self):
        """What an option says it does is what is told once it is taken: classes, species, backgrounds, scores."""
        bad = self.ask("""({ moved, levelup, derive, src, ready }) => {
          const bad = [];
          for (const who of ['shadow', 'arcanist', 'warpriest']) {
            const ch = ready(who), before = derive(ch, src), whole = JSON.stringify(ch);
            const all = [...src.classes.map((c) => [c.id, (x) => moved.setClass(x, 0, c.id)]),
              ...src.species.map((s) => [s.id, (x) => levelup.pickSpecies(x, s.id, before)]),
              ...src.backgrounds.map((b) => [b.id, (x) => levelup.pickBackground(x, b.id, src)]),
              ...['str', 'dex', 'con', 'int', 'wis', 'cha'].map((a) => [a, (x) => moved.setScore(x, a, 15)])];
            for (const [name, change] of all) {
              const said = moved.preview(ch, change, src).rows;
              const did = moved.whatMoved(before, derive(change(structuredClone(ch)), src));
              if (JSON.stringify(said) !== JSON.stringify(did)) bad.push(who + ' ' + name);
            }
            if (JSON.stringify(ch) !== whole) bad.push(who + ' was changed by looking');
          }
          return bad;
        }""")
        self.assertEqual(bad, [])

    def test_the_odds_are_a_count(self):
        out = self.ask("""({ odds }) => {
          let bad = 0;
          for (let bonus = -5; bonus <= 17; bonus += 1) for (let dc = 5; dc <= 30; dc += 1) for (const attack of [false, true]) {
            const hit = (f) => (attack && f === 20) || (!(attack && f === 1) && f + bonus >= dc);
            let one = 0, up = 0, down = 0;
            for (let a = 1; a <= 20; a += 1) { one += hit(a); for (let b = 1; b <= 20; b += 1) { up += hit(Math.max(a, b)); down += hit(Math.min(a, b)); } }
            const near = (x, y) => Math.abs(x - y) < 1e-9;
            if (!near(odds.chance(bonus, dc, { attack }), one / 20)) bad += 1;
            if (!near(odds.chance(bonus, dc, { attack, advantage: true }), up / 400)) bad += 1;
            if (!near(odds.chance(bonus, dc, { attack, disadvantage: true }), down / 400)) bad += 1;
            if (!near(odds.chance(bonus, dc, { attack, advantage: true, disadvantage: true }), one / 20)) bad += 1;
          }
          return { bad, bless: odds.chance(5, 15, { dice: [{ dice: '1d4' }] }), bane: odds.chance(5, 15, { dice: [{ dice: '1d4', less: true }] }),
            words: odds.oddsWords(odds.oddsOf({ mod: 5 })), sure: odds.percent(1), nearly: odds.percent(0.9975) };
        }""")
        self.assertEqual(out["bad"], 0)
        self.assertAlmostEqual(out["bless"], 0.675)
        self.assertAlmostEqual(out["bane"], 0.425)
        self.assertEqual(out["words"], "Easy 80%, Medium 55%, Hard 30%")
        self.assertEqual((out["sure"], out["nearly"]), ("100%", "over 99%"))

    def test_the_thirteens(self):
        """All twelve at 12 and at 13, and the two kinds of class with two main abilities."""
        out = self.ask("""({ rules, src }) => {
          const all = (n) => Object.fromEntries(['str', 'dex', 'con', 'int', 'wis', 'cha'].map((a) => [a, n]));
          const who = { classes: [{ class: 'cleric', level: 1 }] };
          const at = (scores, ch = who) => rules.multiclassOptions(ch, scores, src.classes);
          const say = (id, scores, ch) => at(scores, ch).find((c) => c.id === id);
          return { twelve: at(all(12)).filter((c) => c.ok).length, thirteen: at(all(13)).filter((c) => c.ok).length,
            near: at(all(12)).filter((c) => c.near).map((c) => c.id).sort(),
            either: say('fighter', { ...all(8), wis: 13, dex: 13 }), neither: say('fighter', { ...all(8), wis: 13, dex: 12 }),
            both: say('monk', { ...all(8), wis: 13, dex: 12 }), own: say('wizard', { ...all(8), int: 13, wis: 12 }) };
        }""")
        self.assertEqual((out["twelve"], out["thirteen"]), (0, 11))
        self.assertEqual(out["near"], sorted(["barbarian", "bard", "druid", "fighter", "rogue", "sorcerer", "warlock", "wizard"]))
        self.assertTrue(out["either"]["ok"])
        self.assertEqual(out["neither"]["why"], "needs Strength or Dexterity 13, you have 12")
        self.assertEqual(out["both"]["why"], "needs Dexterity 13, you have 12")
        self.assertEqual((out["own"]["ok"], out["own"]["why"], out["own"]["mine"]), (False, "", "Cleric needs Wisdom 13, you have 12"))

    def test_formulas_are_read(self):
        """Every formula in the rules says what it said when it was run as code."""
        out = self.ask("""async ({ formula, rules, dataFile }) => {
          const found = new Set();
          const look = (v, key) => { if (Array.isArray(v)) v.forEach((x) => look(x, key));
            else if (v && typeof v === 'object') for (const [k, x] of Object.entries(v)) look(x, k);
            else if (typeof v === 'string' && /^(value|max|formula|dc|amount|bonus|min)$/.test(key) && /\\b(level|pb|str|dex|con|int|wis|cha)\\b|^[\\d+*/() -]+$/.test(v)) found.add(v); };
          for (const f of ['srd-effects.json', 'item-effects.json']) look(await dataFile(f), '');
          const ab = { str: 8, dex: 14, con: 15, int: 9, wis: 18, cha: 20 };
          // As it was: words put in, and the rest run.
          const old = (f, ctx) => { let e = String(f || '0').toLowerCase();
            const vars = { level: ctx.level, classlevel: ctx.level, pb: ctx.proficiencyBonus, prof: ctx.proficiencyBonus };
            for (const [k, v] of Object.entries(ctx.abilities)) vars[k] = Math.floor((v - 10) / 2);
            e = e.replace(/[a-z_]+/g, (t) => (t in vars ? '(' + vars[t] + ')' : '0'));
            if (!/^[\\d+\\-*/().\\s]*$/.test(e)) return 0;
            try { const n = new Function('return (' + e + ')')(); return Number.isFinite(n) ? Math.floor(n) : 0; } catch { return 0; } };
          const bad = [];
          for (const f of [...found, 'level/2', '(pb+1)*2', '-1 + pb', 'pb + cha', '', 'nonsense', '1/0', '10 - 3 - 2', '2 * 3 + 4', '16/4/2'])
            for (let level = 1; level <= 20; level += 1) {
              const ctx = { level, proficiencyBonus: 2 + Math.floor((level - 1) / 4), abilities: ab };
              if (formula.resolveFormula(f, ctx) !== old(f, ctx)) { bad.push([f, level, formula.resolveFormula(f, ctx), old(f, ctx)]); break; } }
          const { formulaProblem } = await import('/homebrew/effects.js');
          return { bad, n: found.size, word: formulaProblem('proficency + 1'), min: formula.resolveFormula('min(level, 5) + floor(3/2)', { level: 9 }),
            code: formula.resolveFormula('constructor', { level: 9 }) };
        }""")
        self.assertEqual(out["bad"], [])
        self.assertGreater(out["n"], 5)
        self.assertIn('"proficency"', out["word"])
        self.assertEqual((out["min"], out["code"]), (6, 0))
        for path in [*(link.APP / "core").glob("*.js"), link.APP / "homebrew" / "effects.js"]:
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?<![\w.])Function\(", path.name)

    def test_what_is_suggested(self):
        """For all twelve: 27 points, the highest on the main ability, and first spells that fill the book."""
        out = self.ask("""({ rules, src, RECIPES, ready, derive, levelup }) => ({
          scores: src.classes.map((c) => { const s = rules.suggestPointBuy(c), top = Math.max(...Object.values(s));
            const p = rules.placeScores([15, 14, 13, 12, 10, 8], c), lead = rules.mainAbilities(c).list;
            return [c.id, rules.pointBuySpend(s).spent, lead.some((a) => s[a] === top), lead.some((a) => p[a] === 15)]; }),
          ready: RECIPES.map((r) => { const h = ready(r.id), d = derive(h, src);
            return [r.id, levelup.openQuestions(h, d, src).length, levelup.rulesBroken(h, d, src).length]; }) })""")
        self.assertEqual(len(out["scores"]), 12)
        for cls, spent, main, placed in out["scores"]:
            self.assertEqual((cls, spent, main, placed), (cls, 27, True, True))
        self.assertEqual([r[1:] for r in out["ready"]], [[0, 0]] * 8)

    def test_one_to_twenty(self):
        """Each class, level by level, with the first answer to each question: nothing is left open."""
        out = self.ask("""({ derive, setChoice, levelup, rules, src }) => {
          const left = [];
          for (const cls of src.classes) {
            let ch = { id: 'x', name: 'x', species: 'orc', background: 'soldier', abilityMethod: 'manual', abilities: { str: 14, dex: 14, con: 14, int: 14, wis: 14, cha: 14 },
              skills: [], choices: {}, toggles: {}, inventory: [], spells: { known: [], prepared: [] }, classes: [{ class: cls.id, level: 1, subclass: null }] };
            ch = levelup.pickBackground(ch, 'soldier', src);
            for (let level = 1; level <= 20; level += 1) {
              if (level > 1) ch = levelup.raise(ch, 0, null, 3).hero;
              let open;
              for (let go = 0; go < 60; go += 1) {
                const d = derive(ch, src);
                open = levelup.openQuestions(ch, d, src);
                if (!open.length) break;
                const q = open[0];
                if (/^subclass/.test(q.key)) ch.classes[0].subclass = cls.subclasses[0].id;
                else if (q.key === 'skills') {
                  const free = Object.keys(d.skills).find((s) => !d.skills[s].proficient && cls.skillChoices.toLowerCase().includes(s))
                    || Object.keys(d.skills).find((s) => !d.skills[s].proficient);
                  ch = { ...ch, skills: [...ch.skills, free] };
                } else if (q.key === 'spells') {
                  const b = rules.spellbookProblems(ch, src.classes, src.spells, d.grantedSpells.map((s) => s.name));
                  const top = rules.topSpellLevel(ch.classes[0]), low = b.count.cantrips < b.budget.cantrips, key = low ? 'known' : 'prepared';
                  const s = src.spells.find((x) => (low ? x.level === 0 : x.level > 0 && x.level <= top) && rules.onLists(x, low ? b.cantripLists : b.spellLists)
                    && !ch.spells[key].includes(x.id) && !d.grantedSpells.some((g) => g.name === x.name));
                  ch = { ...ch, spells: { ...ch.spells, [key]: [...ch.spells[key], s.id] } };
                } else { const c = d.choices.find((x) => x.key === q.key); if (!c.options.length) break; ch = setChoice({ ...ch, choices: { ...ch.choices } }, c, c.options[0].key) || ch; }
              }
              if (open.length) { left.push(cls.id + ' ' + level + ': ' + open.map((q) => q.key).join()); break; }
            }
            if (Object.keys(ch.classes[0].rolls).length !== 19) left.push(cls.id + ' rolls');
          }
          return left;
        }""")
        self.assertEqual(out, [])

    def test_rolled_hit_points(self):
        out = self.ask("""({ derive, src, ready }) => {
          const hp = (rolls, more = {}) => { const h = ready('vanguard'); Object.assign(h.classes[0], { level: 3, rolls }); Object.assign(h, more); return derive(h, src).hp.max; };
          return [hp(undefined), hp({ 2: 1, 3: 10 }), hp({ 2: 99 }), hp({ 9: 1 }), hp({ 2: 1 }, { abilities: { str: 10, dex: 10, con: 5, int: 10, wis: 10, cha: 10 } })];
        }""")
        # d10 and Con +2: 12, then 8 a level. A roll counts as it is, never over the die, and only up to the level.
        self.assertEqual(out[:4], [28, 27, 32, 28])
        # Con -2: 8, at least 1 for the rolled one, 4 for the other.
        self.assertEqual(out[4], 13)

    def test_taken_back_whole(self):
        out = self.ask("""({ back, levelup, moved, derive, src, ready }) => {
          const sorted = (v) => JSON.stringify(v, (_, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.entries(x).sort()) : x));
          const ch = ready('arcanist'); ch.classes[0].level = 3; ch.classes[0].subclass = 'evoker';
          const d = derive(ch, src), keys = d.choices.map((c) => c.key), bad = [];
          for (const [name, change] of [['class', (x) => moved.setClass(x, 0, 'bard')], ['subclass', (x) => { x.classes[0].subclass = null; return x; }],
            ['species', (x) => levelup.pickSpecies(x, 'orc', d)], ['background', (x) => levelup.pickBackground(x, 'soldier', src)], ['score', (x) => moved.setScore(x, 'dex', 8)]]) {
            const next = change(structuredClone(ch)), diff = back.buildDiff(ch, next, keys);
            Object.assign(next, { hp: { max: 1, current: 1 }, currency: { gp: 999 }, inventory: [] });      // an evening of play
            const got = back.takenBack(next, diff);
            if (got.hp.current !== 1 || got.currency.gp !== 999 || got.inventory.length) bad.push(name + ' took back play');
            if (sorted({ ...got, hp: 0, currency: 0, inventory: 0 }) !== sorted({ ...ch, hp: 0, currency: 0, inventory: 0 })) bad.push(name);
          }
          const a = moved.setScore(structuredClone(ch), 'dex', 8), diff = back.buildDiff(ch, a, keys);
          return { bad, late: back.takenBack(moved.setScore(structuredClone(a), 'dex', 12), diff), stance: back.buildDiff(ch, { ...ch, toggles: { rage: true } }, keys) };
        }""")
        self.assertEqual(out, {"bad": [], "late": None, "stance": []})

    def test_a_trial_says_the_same_twice(self):
        out = self.ask("""async ({ src, ready, dataFile }) => {
          const { tryHero } = await import('/sim/herotry.js');
          const { mechanics } = await dataFile('spell-mechanics.json');
          const go = (h, more = {}) => tryHero(h, { sources: src, monsters: src.monsters, spells: src.spells, mechanics, ...more });
          const rogue = ready('shadow'); rogue.classes[0].level = 5;
          const [a, b] = [await go(rogue), await go(rogue)];
          const bare = { ...ready('shadow'), species: null, background: null, classes: [{ class: 'nobody', level: 1 }], choices: {}, toggles: {} };
          return { a, same: JSON.stringify(a) === JSON.stringify(b), none: await go(bare), stopped: await go(rogue, { rest: async () => false }) };
        }""")
        self.assertTrue(out["same"])
        self.assertEqual(out["a"]["best"]["name"], "Sneak Attack")
        self.assertGreater(out["a"]["mine"]["damage"], 0)
        self.assertEqual((out["none"]["none"], "mine" in out["none"], out["stopped"]), (True, False, None))


class Phone(Screens):
    """360 px, one step at a time."""

    def build(self, **more):
        if more:
            self.keep("characters", {**hero("kim", "Kim Ironhand"), **more})
        page = self.open("build")
        page.set_viewport_size({"width": 360, "height": 740})
        page.evaluate("() => localStorage.removeItem('toonanvil.build.steps')")
        page.reload()
        page.wait_for_selector(".steps [aria-current=step]")
        return page

    def fits(self, page):
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)

    def step(self, page):
        return page.locator(".steps [aria-current=step] .step-name").inner_text()

    def newest(self):
        files = [f for f in (self.sandbox.data / "characters").glob("*.json") if f.stem != "kim"]
        return self.disk("characters", files[0].stem) if files else {}

    def test_next_goes_all_the_way(self):
        page = self.build()
        self.press(page, "New character")
        page.wait_for_selector(".gallery-card:visible")
        seen = [self.step(page)]
        while page.locator(".steps-foot button:has-text('Next')").count():
            self.fits(page)
            page.locator(".steps-foot button:has-text('Next')").click()
            seen.append(self.step(page))
        self.assertEqual(seen, ["Class", "Origin", "Scores", "Skills", "Equipment", "Ready"])
        # A question in the list goes to its step.
        page.click("#level-guide button:text-is('Background')")
        self.assertEqual(self.step(page), "Origin")
        self.assertEqual(page.evaluate("() => document.activeElement.getAttribute('aria-label')"), "Background")
        self.assertEqual(page.crashed, [])

    def test_a_ready_hero(self):
        page = self.build()
        page.click("summary:has-text('Start from a ready hero')")
        page.click(".ready-hero:has-text('Arcanist')")
        self.shows(page, "Nothing is open and nothing is against the rules.", "main")
        self.assertEqual(self.step(page), "Ready")
        self.fits(page)
        made = self.newest()
        self.assertEqual((made["classes"][0]["class"], len(made["spells"]["prepared"])), ("wizard", 4))
        page.click(".step:has-text('Spells')")
        page.click(".spell-fold summary:has-text('Fire Bolt')")
        self.shows(page, "hurl a mote of fire", "[data-choice=spells]")
        page.click(".pick-row:has-text('Fire Bolt') button:text-is('Drop')")
        self.shows(page, "Cantrips 2 of 3", "[data-choice=spells]")
        page.click(".shelves button:has-text('Cantrips')")
        page.click(".pick-row:has-text('Shocking Grasp') button:text-is('Learn')")
        self.shows(page, "Cantrips 3 of 3", "[data-choice=spells]")
        self.fits(page)
        self.assertEqual(page.crashed, [])

    def test_scores_are_said_and_taken_back(self):
        page = self.build(classes=[{"class": "wizard", "subclass": None, "level": 1}], abilityMethod="pointbuy",
                          abilities=dict.fromkeys(("str", "dex", "con", "int", "wis", "cha"), 10))
        page.click(".step:has-text('Scores')")
        page.click("[aria-label^='Dexterity up']")
        self.shows(page, "13 / 27 points spent", "main")
        page.click("[aria-label^='Dexterity up']")
        self.shows(page, "Dexterity 11 to 12: AC 10 to 11", ".numbers")
        self.until(page, "() => document.querySelector('#build-said').textContent.includes('AC 10 to 11')", None)
        page.click(".numbers button:text-is('Take back')")
        self.shows(page, "13 / 27 points spent", "main")
        page.click("text=Suggest for a Wizard")
        self.shows(page, "27 / 27 points spent", "main")
        self.assertEqual(self.disk("characters", "kim")["abilities"]["int"], 15)
        self.assertEqual(page.locator(".score-steps button[aria-label*=' up']:enabled").count(), 0)
        self.fits(page)
        # A name moves no number, and nothing is said about it.
        page.click(".step:has-text('Class')")
        page.fill("main input[type=text]", "Ada")
        page.keyboard.press("Tab")
        self.came(lambda: self.disk("characters", "kim")["name"], "Ada")
        self.until(page, "() => document.querySelector('#build-said').textContent === ''", None)

    def test_a_roll_is_one_line_and_a_swap_keeps_the_numbers(self):
        page = self.build(abilityMethod="roll")
        page.click(".step:has-text('Scores')")
        page.click("text=Roll 4d6 drop lowest")
        said = lambda: [e for e in self.story("journal") if "rolled ability scores" in e["payload"]["text"]]
        self.came(lambda: len(said()), 1)
        was = self.disk("characters", "kim")["abilities"]
        page.click("[aria-label='Swap Strength']")
        page.click("[aria-label='Swap Strength with Charisma']")
        self.came(lambda: (self.disk("characters", "kim")["abilities"]["str"], self.disk("characters", "kim")["abilities"]["cha"]),
                  (was["cha"], was["str"]))
        self.assertEqual(len(said()), 1)

    def test_a_level_is_written_once(self):
        page = self.build(classes=[{"class": "fighter", "subclass": None, "level": 2}], background="soldier",
                          hp={"max": 20, "current": 20, "temp": 0})
        page.click(".step:has-text('Class')")
        page.click("text=Level up to 3")
        page.click("button:text-is('Roll a d10')")
        self.shows(page, "The roll stands.", "#level-page")
        rolled = page.locator("#level-page").inner_text().split("Rolled ")[1].split(" ")[0]
        self.assertEqual(self.disk("characters", "kim")["classes"][0]["level"], 2)
        # Out and in again is no second roll.
        page.click("#level-foot button:text-is('Cancel')")
        page.click("text=Level up to 3")
        self.shows(page, f"Rolled {rolled} on a d10.", "#level-page")
        page.locator("[data-choice='subclass:0'] select").select_option("champion")
        self.assertIsNone(self.disk("characters", "kim")["classes"][0]["subclass"])
        self.fits(page)
        page.locator("#level-foot .act").first.click()
        self.came(lambda: self.disk("characters", "kim")["classes"][0],
                  {"class": "fighter", "subclass": "champion", "level": 3, "rolls": {"3": int(rolled)}})
        self.came(lambda: [e["payload"]["level"] for e in self.story("level_up")], [3])
        self.assertEqual(len([e for e in self.story("journal") if "for hit points" in e["payload"]["text"]]), 1)
        self.assertEqual(page.crashed, [])

    def test_no_higher_than_the_grant(self):
        self.host()
        token = self.seat("Kim", claim="kim")
        self.assertEqual(self.post("/api/table/forge", {"open": False}, token=self.dm).status, 200)
        page = self.open("sheet", token=token)
        self.assertEqual(page.locator("nav button:text-is('Build')").count(), 0)
        self.post("/api/table/grant", {"characterId": "kim", "toLevel": 4}, token=self.dm)
        page.reload()
        page.click("nav button:text-is('Build')")
        page.wait_for_selector("text=Level up to 4")
        page.click("text=Level up to 4")
        page.locator("#level-foot .act").first.click()
        self.came(lambda: self.disk("characters", "kim")["classes"][0]["level"], 4)
        page.reload()                                   # the grant is spent, and Build is gone again
        page.wait_for_selector("main button:visible")
        self.assertEqual(page.locator("text=Level up to").count(), 0)

    def test_the_odds_on_the_sheet_follow_the_next_roll(self):
        self.keep("characters", hero("kim", "Kim Ironhand"))
        page = self.open("sheet")
        page.set_viewport_size({"width": 360, "height": 740})
        self.press(page, "Show the odds")
        first = page.locator(".skill .roll-odds").first
        first.wait_for()
        was = first.inner_text()
        page.click("#rollmode button:text-is('Advantage')")
        self.assertNotEqual(first.inner_text(), was)
        self.fits(page)
        self.assertEqual(page.crashed, [])

    def test_words_can_be_read_in_all_twelve(self):
        """The contrast of what is on the page, in each class, light and dark: 4.5 to 1."""
        page = self.build(species="human", background="soldier")
        for cls in ("barbarian", "bard", "cleric", "druid", "fighter", "monk", "paladin", "ranger", "rogue",
                    "sorcerer", "warlock", "wizard"):
            self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": cls, "subclass": None, "level": 1}]})
            for scheme in ("light", "dark"):
                page.emulate_media(color_scheme=scheme, reduced_motion="reduce")
                page.reload()
                page.wait_for_selector(".steps [aria-current=step]")
                for step in ("Class", "Origin", "Scores", "Skills", "Ready"):
                    with self.subTest((cls, scheme, step)):
                        page.click(f".step:has-text('{step}')")
                        page.evaluate("() => document.fonts.ready")
                        self.assertEqual(page.evaluate(DIM), [])
                        self.fits(page)


# Every visible bit of text in what is new, with the first solid colour behind it.
DIM = """() => {
  const rgb = (c) => { const x = document.createElement('canvas').getContext('2d'); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data]; };
  const light = ([r, g, b]) => { const f = (v) => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; return .2126 * f(r) + .7152 * f(g) + .0722 * f(b); };
  const bad = [], seen = new Map();
  for (const n of document.querySelectorAll('.steps *, .numbers *, .origin-card *, .skill-odds *, .ready-hero *, .questions *, .score-steps *, .closed-classes *, .gallery-card *, .odds-how *, .ready-said')) {
    if (n.closest(':disabled') || !n.getClientRects().length || ![...n.childNodes].some((t) => t.nodeType === 3 && t.data.trim())) continue;
    let p = n, back = null;
    while (p && !back) { const c = getComputedStyle(p).backgroundColor, v = rgb(c); if (v[3] === 255) back = v; p = p.parentElement; }
    const front = getComputedStyle(n).color, key = front + back;
    if (seen.has(key)) continue;
    seen.set(key, 1);
    if (!back) continue;                     // only the pattern of the page is behind it
    const [a, b] = [light(rgb(front)), light(back)].sort((x, y) => y - x), ratio = (a + .05) / (b + .05);
    if (ratio < 4.5 || parseFloat(getComputedStyle(n).fontSize) < 13) bad.push(`${n.className || n.tagName} "${n.textContent.slice(0, 20)}" ${ratio.toFixed(2)} ${getComputedStyle(n).fontSize}`);
  }
  return bad;
}"""


if __name__ == "__main__":
    import unittest
    unittest.main()
