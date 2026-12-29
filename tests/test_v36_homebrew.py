"""The effect editor and "Keep this version", as a person uses them.

Each ends on a hero's sheet: the number there is what the work was for.
"""
from __future__ import annotations

import json
import unittest

from tests.doors import hero_page
from tests.test_link import hero
from tests.test_words import Screens, setUpModule, tearDownModule  # noqa: F401

PAGE = """<html><body><header><p class="eyebrow">Fighter subclass 2024</p><h1>Storm Guard</h1></header>
<div class="panel"><span class="lvl">Level 3</span><h3>Frost Plate</h3>
<p>While you aren't wearing armor, your base AC equals 13 + your Dexterity modifier.</p></div>
<div class="panel"><span class="lvl">Level 3</span><h3>Old Oath</h3><p>You swore to the storm, and it listens.</p></div>
</body></html>"""
GUARD = {"id": "storm-guard", "name": "Storm Guard", "kind": "subclass", "class": "fighter", "ruleset": "2024",
         "mapped": True, "sourceFile": "storm.html", "features": [
             {"id": "frost-plate", "level": 3, "name": "Frost Plate", "mappingStatus": "auto",
              "text": "While you aren't wearing armor, your base AC equals 13 + your Dexterity modifier.",
              "effects": [{"type": "ac_formula", "base": 13, "ability": "dex", "allowShield": False, "requiresNoArmor": True}]},
             {"id": "old-oath", "level": 3, "name": "Old Oath", "mappingStatus": "unmapped",
              "text": "You swore to the storm, and it listens.", "effects": [{"type": "narrative_only"}]}]}

# A campaign as short as a sum: each point of armour class over 12 is worth a tenth.
# The last line is what the written campaign counts, and the app measures in that one. Without its rule a subclass
# stands a hair lower: one of 12 is level then, and is not one whose rule never did anything.
QUICK = """
export function runCampaign({ classId, subclassId, sources }) {
  const brew = sources.homebrew.find((h) => h.id === subclassId);
  const ac = brew ? brew.features.flatMap((f) => f.effects).find((e) => e.type === 'ac_formula')?.base ?? 11.99 : 12;
  const metrics = { stDpr: 10 * (1 + (ac - 12) * 0.35), dpr: 10, fallRate: 0.4, wipeRate: 0.02, cpa: 0, downRate: 0, encounters: 1,
    hits: (1 + (ac - 12) * 0.35), hurt: 1, helps: 0.2 };
  return { metrics, violations: [] };
}
export const makeCharacter = () => { throw new Error('nobody pays for anything here'); };
"""
GUIDE = "export const buildGuide = () => ({ combat: [], roleplay: [], comparative: [], limits: [] });"


class Bench(Screens):
    HOT = json.loads(json.dumps(GUARD).replace('"base": 13', '"base": 14'))

    def setUp(self):
        super().setUp()
        kim = hero("kim", "Kim Ironhand")
        kim["classes"][0]["subclass"] = "storm-guard"
        self.keep("characters", kim)

    def bench(self, **kw):
        page = self.open("dm-setup", role="dm", **kw)
        self.shows(page, "Ingest a homebrew page")
        page.wait_for_selector(".hb-drop")       # the workshop comes a moment after its heading
        return page

    def quick(self, page):
        page.route("**/sim/campaign.js", lambda r: r.fulfill(content_type="text/javascript", body=QUICK))
        page.route("**/sim/playguide.js", lambda r: r.fulfill(content_type="text/javascript", body=GUIDE))

    def drop_page(self, page, html=PAGE):
        page.evaluate("""(html) => { const dt = new DataTransfer(); dt.items.add(new File([html], 'storm.html', { type: 'text/html' }));
          document.querySelector('[aria-label="Drop homebrew pages or PDF books"]')
            .dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt })); }""", html)
        page.wait_for_selector(".hb-review")
        page.crashed.clear()        # the harness's own scripts, refused in the page's sandbox

    def unfold(self, page, feature):
        fold = page.locator(".hb-feature", has=page.locator(f"summary strong:text-is('{feature}')"))
        if not fold.evaluate("(n) => n.open"):
            fold.locator("> summary").click()
        return fold

    def edit(self, page):
        page.click("button[aria-label='Edit Storm Guard']")
        page.wait_for_selector(".hb-review")

    def on_sheet(self, where=".f-lead:has-text('Armor Class')", local=None, door="defences"):
        """What Kim's own sheet says behind a door, or on its first screen, opened now."""
        page = local or self.page(role="player", last="kim")
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("main [data-rendered='sheet'] .hero-vitals")
        if door:
            hero_page(page, door)
        page.wait_for_selector(f"main [data-rendered='sheet'] {where}")
        out = page.locator(f"main {where}").first.inner_text()
        if not local:
            self.contexts.pop().close()
        return " ".join(out.split())

    def effects(self, i=0):
        return self.disk("homebrew", "storm-guard")["features"][i]["effects"]


class Editor(Bench):
    def test_the_form_offers_no_moment_that_no_fight_plays_and_the_chip_calls_it_not_live(self):
        """"Hit Points back, When a friend is hurt" could be made, and "It counts in the test fights" stood beside it."""
        hum = {"id": "hum", "level": 3, "name": "Hum", "mappingStatus": "hand", "text": "You hum.",
               "effects": [{"type": "friend_help", "gives": "heal", "amount": "5", "to": 1, "when": "turn"}]}
        self.keep("homebrew", {**GUARD, "features": [hum]})
        page = self.bench()
        self.edit(page)
        chip = page.locator(".hb-feature summary .chip").first
        self.assertEqual(chip.inner_text().lower(), "in the test fights only")
        self.assertNotIn("ok", chip.get_attribute("class").split())
        self.unfold(page, "Hum").get_by_text("Change", exact=True).click()
        page.wait_for_selector(".rule-form [data-keep$=':when']")
        shut = page.eval_on_selector_all(".rule-form [data-keep$=':when'] option", "(all) => all.filter((o) => o.disabled).map((o) => o.value).sort()")
        self.assertEqual(shut, ["always", "failed", "hurt", "miss", "rest", "struck", "theirhit"])

    def test_a_wrong_guess_is_changed_and_the_sheet_follows(self):
        self.keep("homebrew", GUARD)
        self.assertIn("14", self.on_sheet())
        page = self.bench()
        self.edit(page)
        self.unfold(page, "Frost Plate").get_by_text("Change", exact=True).click()
        page.fill(".rule-form input[type=number]", "16")
        self.shows(page, "AC = 16 + DEX mod", ".rule-live")
        self.press(page, "Use this rule")
        self.shows(page, "Not what was guessed", ".hb-review")
        self.press(page, "Save changes")
        self.told(page, "Kim Ironhand has it, and the sheet follows.")
        self.assertIn("17", self.on_sheet())
        self.assertEqual(self.disk("homebrew", "storm-guard")["features"][0]["mappingStatus"], "hand")
        # Opened again, it is still there, and the guess is one tap away.
        page.wait_for_selector(".hb-review", state="detached")
        self.edit(page)
        fold = self.unfold(page, "Frost Plate")
        self.shows(page, "AC = 16 + DEX mod", ".hb-review")
        fold.get_by_text("Back to the guess").click()
        self.shows(page, "AC = 13 + DEX mod", ".hb-review")
        self.press(page, "Save changes")
        self.came(lambda: self.effects()[0]["base"], 13)

    def test_a_missing_rule_is_added_from_the_list(self):
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        self.unfold(page, "Old Oath").get_by_text("Add a rule").click()
        self.shows(page, "Half damage of the types you choose", ".rule-kinds")
        for name in page.evaluate("() => [...document.querySelectorAll('.rule-kinds button')].map((b) => b.innerText)"):
            self.assertNotIn("_", name)
        page.click(".rule-kinds button:has-text('Resistance to damage')")
        page.uncheck(".rule-check:has-text('Poison') input")
        self.shows(page, "Choose at least one type of damage", ".rule-form")
        self.press(page, "Add this rule")            # it is not finished, so it stays
        self.assertEqual(page.locator(".rule-form").count(), 1)
        page.check(".rule-check:has-text('Cold') input")
        self.press(page, "Add this rule")
        self.shows(page, "Resistance to cold", ".hb-review")
        self.press(page, "Save changes")
        self.told(page, "Saved Storm Guard: 2/2")
        self.assertEqual(self.effects(1), [{"type": "resistance", "types": ["cold"]}])
        self.assertIn("cold", self.on_sheet(".facts"))

    def test_dice_and_sums_are_checked_as_they_are_typed(self):
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        fold = self.unfold(page, "Old Oath")
        fold.get_by_text("Add a rule").click()
        page.click(".rule-kinds button:has-text('Something to spend')")
        most = page.get_by_label("How many")
        for typed, said in (("strenght", "not a word it knows"), ("pb +", "does not add up"), ("1/0", "divides by zero")):
            most.fill(typed)
            self.shows(page, said, ".rule-form")
        most.fill("pb + 1")
        self.shows(page, "Resource: Old Oath (max pb + 1, long rest)", ".rule-live")
        self.press(page, "Save changes")             # an open form is not dropped without a word
        self.told(page, 'A rule in "Old Oath" is not finished')
        self.press(page, "Add this rule")
        fold.get_by_text("Add a rule").click()
        page.click(".rule-kinds button:has-text('Extra damage')")
        page.get_by_label("Dice", exact=True).fill("2d")
        self.shows(page, "Dice such as 1d6", ".rule-form")
        page.get_by_label("Dice", exact=True).fill("2d8")
        self.press(page, "Add this rule")
        fold.get_by_text("Add a rule").click()
        page.click(".rule-kinds button:has-text('Something to do on a turn')")
        pools = page.locator(".rule-form select").first.locator("option").all_inner_texts()
        self.assertIn("Old Oath", pools)
        self.assertIn("Second Wind", pools)
        page.locator(".rule-form select").first.select_option("Old Oath")
        self.press(page, "Add this rule")
        self.press(page, "Save changes")
        self.told(page, "Saved Storm Guard")
        self.assertIn("Old Oath", self.on_sheet("#play-spend, .stones", door="features"))

    def test_taken_back_removed_and_discarded(self):
        self.keep("homebrew", {**GUARD, "features": [GUARD["features"][0], {**GUARD["features"][1], "mappingStatus": "hand",
                                                     "effects": [{"type": "crit_range", "range": 19}]}]})
        before = self.disk("homebrew", "storm-guard")
        page = self.bench()
        self.edit(page)
        fold = self.unfold(page, "Frost Plate")
        fold.get_by_text("Change", exact=True).click()
        page.fill(".rule-form input[type=number]", "18")
        self.press(page, "Use this rule")
        fold.get_by_text("Take back the change").click()
        self.shows(page, "AC = 13 + DEX mod", ".hb-review")
        self.assertEqual(page.locator(".hb-review .chip:text-is('changed')").count(), 0)
        self.press(page, "Save changes")             # nothing changed, so nothing is written
        page.wait_for_selector(".hb-review", state="detached")
        self.assertEqual(self.disk("homebrew", "storm-guard"), before)
        self.edit(page)
        fold = self.unfold(page, "Old Oath")
        fold.get_by_text("Remove", exact=True).click()
        self.shows(page, "Removed when you save", ".hb-review")
        fold.get_by_text("Put back").click()
        fold.get_by_text("Remove", exact=True).click()
        self.press(page, "Discard")
        self.assertEqual(self.disk("homebrew", "storm-guard"), before)
        self.edit(page)
        self.unfold(page, "Old Oath").get_by_text("Remove", exact=True).click()
        self.press(page, "Save changes")
        self.came(lambda: self.effects(1), [{"type": "narrative_only"}])

    def test_the_same_page_again_leaves_a_rule_made_by_hand(self):
        page = self.bench()
        self.drop_page(page)
        self.unfold(page, "Frost Plate").get_by_text("Change", exact=True).click()
        page.fill(".rule-form input[type=number]", "15")
        self.press(page, "Use this rule")
        self.press(page, "Save to library")
        self.told(page, "Saved Storm Guard")
        page.wait_for_selector(".hb-review", state="detached")
        self.drop_page(page, PAGE.replace("it listens", "it hears you"))
        self.shows(page, "The rules you set by hand are kept", ".hb-review")
        self.press(page, "Save to library")
        page.wait_for_selector(".hb-review", state="detached")
        self.came(lambda: "hears you" in json.dumps(self.disk("homebrew", "storm-guard")), True)
        self.assertEqual(self.effects()[0]["base"], 15)
        self.assertIn("16", self.on_sheet())

    def test_a_refused_save_loses_nothing_and_a_second_tap_is_the_same(self):
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        self.unfold(page, "Frost Plate").get_by_text("Change", exact=True).click()
        page.fill(".rule-form input[type=number]", "17")
        self.press(page, "Use this rule")
        self.cut(page)
        self.press(page, "Save changes")
        self.told(page, "Not saved: the server is not answering. Try again.")
        self.shows(page, "AC = 17 + DEX mod", ".hb-review")
        self.mend(page)
        puts = []
        page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
        page.evaluate("""() => { const b = [...document.querySelectorAll('.hb-review button')]
          .find((x) => x.textContent === 'Save changes'); b.click(); b.click(); }""")
        self.told(page, "Saved Storm Guard")
        self.assertEqual(len(puts), 1)
        self.assertEqual(self.effects()[0]["base"], 17)

    def test_two_screens_change_two_features(self):
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        self.unfold(page, "Frost Plate").get_by_text("Change", exact=True).click()
        page.fill(".rule-form input[type=number]", "16")
        self.press(page, "Use this rule")
        other = self.disk("homebrew", "storm-guard")
        other["features"][1]["effects"] = [{"type": "crit_range", "range": 18}]
        self.assertEqual(self.put("/api/homebrew/storm-guard", other).status, 200)
        self.press(page, "Save changes")
        self.told(page, "Saved Storm Guard")
        self.assertEqual([self.effects()[0]["base"], self.effects(1)[0]["range"]], [16, 18])

    def test_every_kind_has_a_form_that_fits_a_phone(self):
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        fold = self.unfold(page, "Old Oath")
        fold.get_by_text("Add a rule").click()
        kinds = page.locator(".rule-kinds button strong").all_inner_texts()
        self.assertGreaterEqual(len(kinds), 16)
        for kind in kinds:
            with self.subTest(kind):
                page.click(f".rule-kinds button:has(strong:text-is({json.dumps(kind)}))")
                page.wait_for_selector(".rule-form .rule-live")
                for more in page.locator(".rule-form summary").all():
                    more.click()
                said = page.inner_text(".rule-form")
                self.assertNotRegex(said, r"undefined|\[object|\bnull\b|\w_\w|\u2014")
                self.assertTrue(page.evaluate("() => document.querySelector('.rule-form').contains(document.activeElement)"))
                small = page.evaluate("""() => [...document.querySelectorAll('.rule-form :is(button, select, textarea, summary, .rule-check, input:not([type=checkbox]))')]
                  .filter((n) => n.offsetParent && n.getBoundingClientRect().height < 43.5).map((n) => n.outerHTML.slice(0, 90))""")
                self.assertEqual(small, [])
                self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 390)
                self.press(page, "Cancel", ".rule-form")
                fold.get_by_text("Add a rule").click()
        self.assertEqual(page.crashed, [])

    def test_a_player_has_no_bench(self):
        self.keep("homebrew", GUARD)
        self.host()
        page = self.page(role="player", token=self.seat("Kim", "kim"), last="kim")
        page.goto(f"{self.base}/#dm-setup")
        page.wait_for_selector("main button:visible")
        self.assertEqual(page.locator("text=Edit Storm Guard").count() + page.locator("[aria-label='Edit Storm Guard']").count(), 0)


class ItemRulesOnTwoScreens(Bench):
    SASH = {"id": "moon-sash", "name": "Moon Sash", "kind": "Wondrous Item", "rarity": "Rare", "attunement": False,
            "text": "The old words.", "effects": [{"type": "ac_bonus", "value": 1, "needsArmor": False}]}
    STRONG = {"type": "ability_set", "ability": "str", "value": 19}

    def rules(self):
        return self.disk("custom-items", "moon-sash")["effects"]

    def opened_rules(self):
        self.keep("custom-items", self.SASH)
        page = self.open("dm-setup", role="dm")
        page.click("summary:has-text('1 custom item')")
        page.click("button[aria-label='Rules of Moon Sash']")
        return page

    def test_a_rule_added_leaves_what_the_other_screen_did(self):
        page = self.opened_rules()
        self.press(page, "Add a rule", ".own-rules")
        page.click(".own-rules .rule-kinds button:has-text('Bonus to saving throws')")
        page.fill(".own-rules .rule-form input[type=number]", "2")
        self.keep("custom-items", {**self.SASH, "text": "New words.", "effects": [*self.SASH["effects"], self.STRONG]})
        page.evaluate("() => { const b = [...document.querySelectorAll('.own-rules button')].find((x) => x.textContent === 'Add this rule'); b.click(); b.click(); }")
        self.came(self.rules, [*self.SASH["effects"], self.STRONG, {"type": "save_bonus", "value": 2}])
        self.assertEqual(self.disk("custom-items", "moon-sash")["text"], "New words.")
        self.shows(page, "Rules (3)", ".own-row")
        self.assertEqual(len(self.rules()), 3, "pressed twice, added once")
        self.assertEqual(page.crashed, [])

    def test_a_rule_removed_is_that_rule_wherever_it_stands_now(self):
        page = self.opened_rules()
        self.keep("custom-items", {**self.SASH, "text": "New words.", "effects": [self.STRONG, *self.SASH["effects"]]})
        page.click("button[aria-label='Remove the rule: +1 to Armor Class']")
        self.came(self.rules, [self.STRONG])
        self.assertEqual(self.disk("custom-items", "moon-sash")["text"], "New words.")
        self.shows(page, "Rules (1)", ".own-row")
        self.assertEqual(page.crashed, [])

    def test_two_rules_removed_quickly_are_both_gone(self):
        self.SASH = {**self.SASH, "effects": [*self.SASH["effects"], {"type": "save_bonus", "value": 1}, self.STRONG]}
        page = self.opened_rules()
        page.evaluate("""() => { for (const w of ['Armor Class', 'saving throw']) {
          const b = [...document.querySelectorAll('.own-rules button')].find((x) => (x.getAttribute('aria-label') || '').includes('Remove the rule') && x.getAttribute('aria-label').includes(w));
          b.click(); b.click(); } }""")
        self.came(self.rules, [self.STRONG])
        self.assertEqual(page.crashed, [])

    def test_two_rules_removed_quickly_are_both_gone_with_no_server(self):
        page = self.page(role="dm")
        crashed = []
        page.on("pageerror", lambda e: crashed.append(str(e)))
        page.goto(f"{self.base}/?storage=memory#dm-setup")
        page.wait_for_selector("main button:visible")
        page.evaluate("async (r) => { await (await import('/core/db.js')).db.put('custom-items', r); }",
                      {**self.SASH, "effects": [*self.SASH["effects"], {"type": "save_bonus", "value": 1}, self.STRONG]})
        if page.text_content("#seat").strip() != "Dungeon Master":
            page.evaluate("() => document.querySelector('#seat').click()")          # it is in the fold of who plays
            page.wait_for_function("() => document.querySelector('#seat').textContent.trim() === 'Dungeon Master'")
        page.evaluate("() => { location.hash = '#dm-world'; }")
        page.wait_for_timeout(300)
        page.evaluate("() => { location.hash = '#dm-setup'; }")
        page.locator("summary:has-text('1 custom item')").evaluate("(s) => s.click()")
        page.locator("button[aria-label='Rules of Moon Sash']").evaluate("(b) => b.click()")
        page.wait_for_selector(".own-rules button", state="attached")
        page.evaluate("""() => { const all = [...document.querySelectorAll('.own-rules button')];
          for (const w of ['Armor Class', 'saving throw']) all.find((x) => (x.getAttribute('aria-label') || '').match(new RegExp(`^Remove the rule.*${w}`))).click(); }""")
        kept = "async () => JSON.stringify((await (await import('/core/db.js')).db.get('custom-items', 'moon-sash')).effects)"
        page.wait_for_timeout(800)
        self.assertEqual(json.loads(page.evaluate(kept)), [self.STRONG])
        self.assertEqual(crashed, [])


class KeepThisVersion(Bench):
    def keep_it(self, page):
        self.edit(page)
        self.press(page, "Measure + auto-balance")
        self.shows(page, "These are not in use yet", ".hb-review")
        self.press(page, "Keep this version")
        page.wait_for_selector(".hb-review", state="detached")

    def test_kept_the_sheet_follows_and_goes_back(self):
        self.keep("homebrew", self.HOT)
        self.assertIn("15", self.on_sheet())
        page = self.bench()
        self.quick(page)
        self.keep_it(page)
        self.told(page, "saved with the balanced numbers. Kim Ironhand has it")
        kept = self.effects()[0]
        self.assertEqual([kept["base"], kept["ownNumbers"]], [12, {"base": 14}])
        self.assertIn("13", self.on_sheet())
        page.reload()
        page.wait_for_selector(".hb-row .chip:text-is('Numbers changed')")
        page.click(".hb-changes summary")
        self.shows(page, "Frost Plate: the armour class starts at 12. Yours was 14.", ".hb-changes")
        self.press(page, "Go back to your own numbers")
        self.came(lambda: self.effects(), self.HOT["features"][0]["effects"])
        self.assertIn("15", self.on_sheet())
        self.assertEqual(page.locator(".hb-row .chip:text-is('Numbers changed')").count(), 0)

    def test_after_an_edit_by_hand_only_the_other_numbers_go_back(self):
        hot = json.loads(json.dumps(self.HOT))
        hot["features"][0]["effects"][0].update(base=12, ownNumbers={"base": 14})
        hot["features"][1]["effects"] = [{"type": "damage_rider", "dice": "1d4", "damageType": "cold", "trigger": "on_hit",
                                          "ownNumbers": {"dice": "1d8"}}]
        self.keep("homebrew", hot)
        page = self.bench()
        self.edit(page)
        self.unfold(page, "Frost Plate").get_by_text("Change", exact=True).click()
        page.fill(".rule-form input[type=number]", "11")
        self.press(page, "Use this rule")
        self.press(page, "Save changes")
        self.told(page, "Saved Storm Guard")
        page.click(".hb-changes summary")
        self.shows(page, "A number you set by hand after the balance stays as you set it.", ".hb-changes")
        self.press(page, "Go back to your own numbers")
        self.came(lambda: self.effects(1)[0], {"type": "damage_rider", "dice": "1d8", "damageType": "cold", "trigger": "on_hit"})
        self.assertEqual(self.effects()[0]["base"], 11)
        self.assertNotIn("ownNumbers", self.effects()[0])

    def test_with_this_browsers_own_storage_and_no_network(self):
        ctx = self.page(role="dm", last="kim")
        ctx.add_init_script("localStorage.setItem('toonanvil.dataSource', 'local')")
        ctx.crashed = []
        self.quick(ctx)
        ctx.goto(f"{self.base}/#dm-setup")
        self.shows(ctx, "Ingest a homebrew page")
        self.assertEqual(ctx.evaluate(self.mode), "local")
        kim = hero("kim", "Kim Ironhand")
        kim["classes"][0]["subclass"] = "storm-guard"
        ctx.evaluate("""async ([kim, brew]) => { const { db } = await import('/core/db.js');
          await db.put('characters', kim); await db.put('homebrew', brew); }""", [kim, self.HOT])
        ctx.reload()
        ctx.wait_for_selector("button[aria-label='Edit Storm Guard']")
        self.keep_it(ctx)
        ctx.wait_for_selector(".hb-row .chip:text-is('Numbers changed')")
        look = """async () => { const { db } = await import('/core/db.js');
          const h = await db.get('homebrew', 'storm-guard'); return h.features[0].effects[0].base; }"""
        self.assertEqual(ctx.evaluate(look), 12)
        seat = "(r) => { localStorage.setItem('toonanvil.role', r); }"
        ctx.evaluate(seat, "player")
        ctx.goto("about:blank")
        self.assertIn("13", self.on_sheet(local=ctx))
        ctx.evaluate(seat, "dm")
        ctx.goto("about:blank")
        ctx.goto(f"{self.base}/#dm-setup")
        ctx.wait_for_selector(".hb-row .chip:text-is('Numbers changed')")
        ctx.context.set_offline(True)
        ctx.click(".hb-changes summary")
        self.press(ctx, "Go back to your own numbers")
        self.until(ctx, "async () => (await (" + look + ")()) === 14")
        self.assertIsNone(serve_file(self))

    def test_a_refused_keep_can_be_pressed_again(self):
        self.keep("homebrew", self.HOT)
        page = self.bench()
        self.quick(page)
        self.edit(page)
        self.press(page, "Measure + auto-balance")
        self.shows(page, "These are not in use yet", ".hb-review")
        self.cut(page)
        self.press(page, "Keep this version")
        self.told(page, "Not saved: the server is not answering. Try again.")
        self.mend(page)
        self.press(page, "Keep this version")
        self.told(page, "saved with the balanced numbers")
        self.assertEqual([self.effects()[0][k] for k in ("base", "ownNumbers")], [12, {"base": 14}])


class TwoDevices(Bench):
    """Two DMs' screens on one subclass, each opened before the other saved."""

    def two(self, brew=GUARD):
        self.keep("homebrew", brew)
        pages = [self.bench(), self.bench()]
        for page in pages:
            self.edit(page)
        return pages

    def add_crit(self, page, feature="Frost Plate"):
        self.unfold(page, feature).get_by_text("Add a rule").click()
        page.click(".rule-kinds button:has-text('Critical hits')")
        self.press(page, "Add this rule")

    def set_ac(self, page, n, press="Save changes"):
        self.unfold(page, "Frost Plate").locator("button:text-is('Change')").first.click()
        page.fill(".rule-form input[type=number]", str(n))
        self.press(page, "Use this rule")
        if press:
            self.press(page, press)

    def types(self):
        return [(e["type"], e.get("base", e.get("range"))) for e in self.effects()]

    def test_two_rules_of_one_feature_are_both_kept(self):
        a, b = self.two()
        self.add_crit(a)
        self.press(a, "Save changes")
        self.told(a, "Saved Storm Guard")
        self.set_ac(b, 15)
        self.told(b, "What another screen changed is in it too.")
        self.assertEqual(self.types(), [("ac_formula", 15), ("crit_range", 19)])
        self.assertIn("16", self.on_sheet())

    def test_a_rule_taken_out_stays_out(self):
        a, b = self.two({**GUARD, "features": [{**GUARD["features"][0], "mappingStatus": "hand",
                         "effects": [*GUARD["features"][0]["effects"], {"type": "crit_range", "range": 19}]}]})
        self.unfold(a, "Frost Plate").get_by_text("Remove", exact=True).click()
        self.press(a, "Save changes")
        self.told(a, "Saved Storm Guard")
        self.set_ac(b, 15)
        self.told(b, "Saved Storm Guard")
        self.assertEqual(self.types(), [("ac_formula", 15)])

    def test_one_rule_changed_twice_is_for_the_dm_to_choose(self):
        for keep, want in (("Keep mine", 15), ("Keep the other one", 17)):
            with self.subTest(keep):
                a, b = self.two()
                self.set_ac(a, 17)
                self.told(a, "Saved Storm Guard")
                self.set_ac(b, 15)
                self.told(b, 'another screen changed a rule in "Frost Plate" too')
                self.assertEqual(self.types(), [("ac_formula", 17)])
                self.shows(b, "AC = 15 + DEX mod", ".hb-review")
                self.shows(b, "There it is: AC = 17 + DEX mod", ".rule-clash")
                self.press(b, keep, ".rule-clash")
                self.press(b, "Save changes")
                b.wait_for_selector(".hb-review", state="detached")
                self.came(self.types, [("ac_formula", want)])
                a.close()
                b.close()

    def test_a_rule_the_other_took_out(self):
        a, b = self.two()
        self.unfold(a, "Frost Plate").locator(".rule-tick input").first.uncheck()
        self.press(a, "Save changes")
        self.told(a, "Saved Storm Guard")
        self.set_ac(b, 15)
        self.shows(b, "Another screen took this rule out.", ".rule-clash")
        self.press(b, "Keep mine", ".rule-clash")
        self.press(b, "Save changes")
        self.came(self.types, [("ac_formula", 15)])

    def test_the_balance_joins_what_the_other_did_and_asks_about_the_same_number(self):
        a, b = self.two(self.HOT)
        self.quick(b)
        self.press(b, "Measure + auto-balance")
        self.shows(b, "These are not in use yet", ".hb-review")
        self.add_crit(a)
        self.press(a, "Save changes")
        self.told(a, "Saved Storm Guard")
        self.press(b, "Keep this version")
        self.told(b, "What another screen changed is in it too. Measure it again.")
        self.assertEqual(self.types(), [("ac_formula", 12), ("crit_range", 19)])
        a.close()
        b.close()
        a, b = self.two(self.HOT)
        self.quick(b)
        self.press(b, "Measure + auto-balance")
        self.shows(b, "These are not in use yet", ".hb-review")
        self.set_ac(a, 16)
        self.told(a, "Saved Storm Guard")
        self.press(b, "Keep this version")
        self.shows(b, "There it is: AC = 16 + DEX mod", ".rule-clash")
        self.assertEqual(self.types(), [("ac_formula", 16)])
        self.press(b, "Keep mine", ".rule-clash")
        self.press(b, "Save changes")
        self.came(lambda: [self.effects()[0].get(k) for k in ("base", "ownNumbers")], [12, {"base": 14}])

    def test_going_back_asks_about_a_number_the_other_set(self):
        hot = json.loads(json.dumps(self.HOT))
        hot["features"][0]["effects"][0].update(base=12, ownNumbers={"base": 14})
        for ok, want in ((True, 14), (False, 11)):
            with self.subTest(ok):
                self.keep("homebrew", hot)
                b = self.bench()
                b.evaluate("(ok) => { window.asked = []; window.confirm = (t) => { window.asked.push(t); return ok; }; }", ok)
                b.click(".hb-changes summary")
                # The news of the other screen is still under way.
                b.route("**/api/homebrew", lambda r: r.abort())
                moved = self.disk("homebrew", "storm-guard")
                del moved["features"][0]["effects"][0]["ownNumbers"]
                moved["features"][0]["effects"][0]["base"] = 11
                moved["features"][1]["effects"] = [{"type": "crit_range", "range": 18}]
                self.keep("homebrew", moved)
                b.evaluate("() => [...document.querySelectorAll('.hb-changes button')].at(-1).click()")
                self.told(b, "has your own numbers again" + ("." if ok else ", but for what another screen set by hand."))
                self.assertIn("starts at 11. Another screen set that by hand", b.evaluate("() => window.asked.join()"))
                self.assertEqual([self.effects()[0]["base"], self.effects(1)], [want, [{"type": "crit_range", "range": 18}]])
                b.close()

    def test_a_save_without_an_answer_says_so_and_can_be_pressed_again(self):
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        held = []
        page.route("**/api/homebrew/**", lambda r: held.append(r) if r.request.method == "PUT" else r.fallback())
        self.set_ac(page, 17)
        self.told(page, "Not saved: the server is not answering. Try again.")
        self.shows(page, "AC = 17 + DEX mod", ".hb-review")
        page.unroute("**/api/homebrew/**")
        self.press(page, "Save changes")
        self.told(page, "Saved Storm Guard")
        self.assertEqual(self.types(), [("ac_formula", 17)])


def serve_file(case):
    path = case.sandbox.data / "homebrew" / "storm-guard.json"
    return path if path.exists() else None


if __name__ == "__main__":
    unittest.main()
