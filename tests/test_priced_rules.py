"""Extra dice that are paid for, and a stance that lasts a minute.

The words give a price, so the fights and the sheet take it: a rule that costs
something must come out between none at all and the same for nothing, and must
never spend what is not there. Every sentence here is our own.
"""
from __future__ import annotations

import unittest

import tests.test_words as words
from tests.test_cast_screen import FALLS, SHEET as SHUTTER, Casting
from tests.test_items import NODE, ask
from tests.test_mapping_words import read
from tests.test_written_campaign import rules

# The browser of the last class here: without these two its test is skipped and nobody sees it.
setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

# The measures of a brew over some seeds, up to a level, with what it spent and how often it acted.
PLAY = """
const { scoreWritten } = await import(app + 'sim/written.js');
const play = (c, list, { seeds = 3, maxLevel = 12, first = false } = {}) => {
  const all = Array.from({ length: seeds }, (_, seed) => playFitted({ classId: c, subclassId: 'probe', seed, ...rest, maxLevel,
    sources: { ...sources, homebrew: [brew(c, ...list)] }, ...(first ? {} : { campaign }) }));
  const sum = (f) => all.reduce((n, r) => n + (f(r) || 0), 0);
  return { ...mean(all), dpr: sum((r) => r.metrics.dpr), broken: sum((r) => r.violations.length), ran: sum((r) => r.coverage.features.P),
    spent: (name) => sum((r) => r.coverage.pools?.[name]) };
};
const NONE = [{ type: 'narrative_only' }];
const rider = (more = {}) => ({ type: 'damage_rider', trigger: 'on_hit', dice: '2d8', damageType: 'force', ...more });
const pool = (max, recharge = 'short') => ({ type: 'resource', name: 'Embers', max, recharge });
const EMBER = { resource: 'Embers', amount: 1 };
const stance = (more = {}) => ({ type: 'toggle', key: 'ash', name: 'Ash', options: [{ key: 'off', label: 'Off' }, { key: 'on', label: 'On' }],
  default: 'off', endsOnRest: true, action: 'bonus', ...more });
const IN = { requiresToggle: 'ash:on' };
const same = (a, b) => ['hits', 'hurt', 'helps'].every((k) => a[k] === b[k]);
"""


def fights(script):
    return rules(PLAY + script)


@unittest.skipUnless(NODE, "needs node")
class DiceThatArePaidFor(unittest.TestCase):
    def test_a_price_lies_between_nothing_and_for_free(self):
        got = fights("""
const none = play('fighter', NONE), free = play('fighter', [rider({ oncePerTurn: true })]);
const paid = play('fighter', [rider({ cost: EMBER }), pool('pb')]);
out.order = none.hits < paid.hits && paid.hits < free.hits;
out.spent = paid.spent('Embers') > 0 && paid.spent('Embers') === paid.ran;
out.broken = none.broken + free.broken + paid.broken;
out.empty = same(none, play('fighter', [rider({ cost: EMBER }), pool('0')])) && same(none, play('fighter', [rider({ cost: EMBER })]));
""")
        self.assertEqual(got, {"order": True, "spent": True, "broken": 0, "empty": True})

    def test_a_pool_is_never_overdrawn(self):
        got = fights("""
const p = play('fighter', [rider({ cost: { resource: 'Embers', amount: 2 } }), pool('3', 'long')], { seeds: 1, maxLevel: 3 });
out.even = p.spent('Embers') % 2; out.broken = p.broken; out.some = p.spent('Embers') > 0;
""")
        self.assertEqual(got, {"even": 0, "broken": 0, "some": True})

    def test_the_pool_of_a_class_pays(self):
        got = fights("""
const cost = { resource: 'Channel Divinity', amount: 1 };
const none = play('paladin', NONE), paid = play('paladin', [rider({ cost })]);
out.more = paid.hits > none.hits; out.spent = paid.spent('Channel Divinity') > none.spent('Channel Divinity'); out.broken = paid.broken;
""")
        self.assertEqual(got, {"more": True, "spent": True, "broken": 0})

    def test_a_slot_pays_as_it_does_for_a_spell(self):
        """It is the one slot of the turn, so who has better use for it leaves the dice be."""
        got = fights("""
const cost = { slot: 1 };
const none = play('ranger', NONE), paid = play('ranger', [rider({ cost })]), free = play('ranger', [rider({ oncePerTurn: true })]);
out.order = none.hits < paid.hits && paid.hits < free.hits; out.ran = paid.ran > 0; out.broken = paid.broken;
out.none = same(play('fighter', NONE), play('fighter', [rider({ cost })]));
out.high = same(play('ranger', NONE, { maxLevel: 6 }), play('ranger', [rider({ cost: { slot: 5 } })], { maxLevel: 6 }));
const [w, wp] = [play('warlock', NONE, { seeds: 12, maxLevel: 8 }), play('warlock', [rider({ cost })], { seeds: 12, maxLevel: 8 })];
out.warlock = scoreWritten(wp, w).composite > -0.01;
""")
        self.assertEqual(got, {"order": True, "ran": True, "broken": 0, "none": True, "high": True, "warlock": True})

    def test_the_first_campaign_takes_no_price_and_says_so(self):
        got = fights("""
const { inert } = await import(app + 'sim/executable.js');
const o = { first: true };
out.same = play('fighter', NONE, o).dpr === play('fighter', [rider({ cost: EMBER }), pool('pb')], o).dpr;
out.free = play('fighter', NONE, o).dpr < play('fighter', [rider()], o).dpr;
out.said = [inert(rider({ cost: EMBER })), inert(rider()), inert(stance({ cost: EMBER })), inert(rider({ cost: EMBER }), null, campaign)];
""")
        self.assertEqual(got, {"same": True, "free": True, "said": ["all", None, "all", None]})


@unittest.skipUnless(NODE, "needs node")
class AStanceOfAMinute(unittest.TestCase):
    def test_it_takes_its_action_and_its_price(self):
        got = fights("""
const gift = rider({ dice: '1d6', ...IN });
const none = play('fighter', NONE), always = play('fighter', [rider({ dice: '1d6' })]);
const bonus = play('fighter', [stance(), gift]), action = play('fighter', [stance({ action: 'action' }), gift]);
const few = play('fighter', [stance({ cost: EMBER }), gift, pool('1', 'long')]);
out.order = none.hits < few.hits && few.hits < bonus.hits && bonus.hits < always.hits && action.hits < bonus.hits;
out.paid = few.spent('Embers') > 0; out.broken = [bonus, action, few].reduce((n, x) => n + x.broken, 0);
out.empty = same(none, play('fighter', [stance({ cost: EMBER }), gift, pool('0')]));
const cd = play('cleric', [stance({ cost: { resource: 'Channel Divinity', amount: 1 } }), { type: 'ac_bonus', value: 3, ...IN }]), bare = play('cleric', NONE);
out.guard = cd.hurt < bare.hurt; out.channel = cd.spent('Channel Divinity') > bare.spent('Channel Divinity');
""")
        self.assertEqual(got, {"order": True, "paid": True, "broken": 0, "empty": True, "guard": True, "channel": True})

    def test_one_with_nothing_the_fights_feel_changes_nothing(self):
        got = fights("""
const none = play('monk', NONE);
out.same = [[stance()], [stance(), { type: 'speed_bonus', value: 10, ...IN }],
  [stance({ cost: { resource: 'Focus Points', amount: 1 } }), { type: 'speed_bonus', value: 10, ...IN }]].map((l) => same(none, play('monk', l)));
""")
        self.assertEqual(got["same"], [True] * 3)

    def test_a_stance_more_that_nobody_has_to_enter_makes_nobody_weaker(self):
        """Each takes the action. The third was entered in fights that were nearly over, and cost a turn for nothing."""
        got = fights("""
const of = (n) => ['a', 'b', 'c'].slice(0, n).flatMap((k) => [stance({ key: k, name: k, action: 'action' }), rider({ dice: '2d6', requiresToggle: `${k}:on` })]);
const [none, one, two, three] = [NONE, of(1), of(2), of(3)].map((l) => play('barbarian', l, { seeds: 24, maxLevel: 10 }).hits);
out.gains = one > none; out.second = two > one - 0.006; out.third = three > two - 0.006;
""")
        self.assertEqual(got, {"gains": True, "second": True, "third": True})


@unittest.skipUnless(NODE, "needs node")
class WhatTheWordsGive(unittest.TestCase):
    HIT = "When you hit a creature with a weapon attack, you can "

    def test_a_price_is_on_the_dice_and_no_button_stands_beside_them(self):
        cd = {"resource": "Channel Divinity", "amount": 1}
        own = {"resource": "Gift of Tests", "amount": 1}
        rows = [
            ("cleric", self.HIT + "expend one use of your Channel Divinity to deal an extra 2d8 fire damage.", cd),
            ("monk", "When you hit a creature with an unarmed strike, you can spend 2 ki points to deal an extra 1d8 cold damage.", {"resource": "Focus Points", "amount": 2}),
            ("fighter", self.HIT + "deal an extra 3d6 fire damage. You can use this feature a number of times equal to your proficiency bonus, and you regain all expended uses when you finish a long rest.", own),
            ("paladin", self.HIT + "expend a spell slot of 2nd level or higher to deal an extra 3d6 cold damage.", {"slot": 2}),
            ("ranger", self.HIT + "expend a level 1+ spell slot to deal an extra 2d6 cold damage.", {"slot": 1}),
        ]
        for (_, text, cost), g in zip(rows, read(*[[c, 3, t] for c, t, _ in rows])):
            with self.subTest(text=text):
                self.assertEqual([e["cost"] for e in g["on"] if e["type"] == "damage_rider"], [cost])
                self.assertNotIn("action_option", [e["type"] for e in g["on"]] + g["off"])

    def test_a_price_that_is_not_read_whole_is_offered(self):
        pay = self.HIT + "expend one use of your Channel Divinity to deal an extra 2d8 fire damage"
        rows = [
            pay + ". The target must succeed on a Wisdom saving throw or be frightened until the end of your next turn.",
            pay + ". You can't use this against undead.",
            "While you are in dim light, " + pay[0].lower() + pay[1:] + ".",
            self.HIT + "expend a spell slot to deal an extra 2d8 fire damage, plus 1d8 for each slot level above 1st.",
            self.HIT + "expend a spell slot to deal an extra 2d8 fire damage. The damage increases by 1d8 for each slot level above 1st.",
        ]
        for text, g in zip(rows, read(*[["cleric", 3, t] for t in rows])):
            with self.subTest(text=text):
                self.assertNotIn("damage_rider", [e["type"] for e in g["on"]])
                self.assertIn("damage_rider", g["off"])

    def stances(self, *rows):
        got = read(*[["fighter", 3, t] for t in rows])
        return [next((e for e in g["on"] if e["type"] == "toggle"), None) for g in got], got

    def test_a_minute_is_a_stance_that_starts_switched_off(self):
        ash = "you wreathe yourself in ash for 1 minute. While wreathed, you have resistance to fire damage."
        (free, paid, form, inline), got = self.stances(
            "As a Bonus Action, " + ash,
            "As a Bonus Action, " + ash + " Once you use this feature, you can't use it again until you finish a long rest.",
            "As an action, you can assume a stony shape. This form lasts for 1 minute, or until you are incapacitated or die. While in this form, "
            "you gain the following benefits:\n\n- You have resistance to cold damage.\n- Your speed increases by 10 feet.",
            "As a Bonus Action, you gain a +2 bonus to AC for 1 minute.")
        for t in (free, paid, form, inline):
            self.assertEqual((t["key"], t["default"], t["endsOnRest"]), ("gift-of-tests-stance", "off", True))
        self.assertEqual([t.get("cost") for t in (free, paid)], [None, {"resource": "Gift of Tests", "amount": 1}])
        # read() leaves the action out, so it is asked for by itself.
        self.assertEqual(ask("""
const { suggestForFeature } = await import(app + 'homebrew/mapping.js');
console.log(JSON.stringify(['As a Bonus Action', 'As an action', 'As a Magic action'].map((way) => suggestForFeature({ name: 'G', level: 3,
  text: `${way}, you wreathe yourself in ash for 1 minute. While wreathed, you have resistance to fire damage.` }, { class: 'fighter' })
  .find((s) => s.effect.type === 'toggle').effect.action)));"""), ["bonus", "action", "magic"])
        for g in got:
            gifts = [e for e in g["on"] if e["type"] not in ("toggle", "resource")]
            self.assertTrue(gifts and all(e["requiresToggle"] == "gift-of-tests-stance:on" for e in gifts), g)

    def test_what_is_more_than_that_is_no_stance(self):
        ash = "As a Bonus Action, you wreathe yourself in ash for 1 minute"
        res = " While wreathed, you have resistance to fire damage."
        found, got = self.stances(
            ash + "." + res + " When it ends, you gain one level of exhaustion.",
            ash + ", and each creature within 5 feet of you takes 2d6 fire damage." + res,
            ash + "." + res + " You can expend a spell slot to use it again.",
            ash + ". While you are in dim light, you have resistance to fire damage.",
            ash + ". While wreathed, you shed dim light and need no sleep.",
            ash.replace("1 minute", "10 minutes") + "." + res,
            ash + ". Choose one of the following: you have resistance to fire damage, or you have resistance to cold damage.",
            "As a Bonus Action, choose one ally. For 1 minute, that ally has resistance to fire damage.")
        self.assertEqual(found, [None] * 8)
        for g in got:
            self.assertNotIn("resistance", [e["type"] for e in g["on"]], "what holds for a minute is not always so")


SHEET = """
const { derive } = await import(app + 'core/derive.js');
const acts = await import(app + 'core/heroacts.js');
const [classes, equipment, srdEffects] = await Promise.all(['compendium/classes.json', 'compendium/equipment.json', 'srd-effects.json'].map(read));
const hero = (cls, effects, more = {}) => {
  const src = { classes, equipment, srdEffects, homebrew: [{ id: 'b', name: 'B', kind: 'subclass', class: cls, features: [{ id: 'f', name: 'Cinder', level: 3, text: 'x', effects }] }], species: [], backgrounds: [], feats: [] };
  const c = { abilities: { str: 16, dex: 12, con: 14, int: 10, wis: 14, cha: 14 }, classes: [{ class: cls, level: 5, subclass: 'b' }], ...more };
  return [c, derive(c, src)];
};
const EMBER = { resource: 'Embers', amount: 2 };
const pool = { type: 'resource', name: 'Embers', max: '3', recharge: 'long' };
const rider = (cost) => ({ type: 'damage_rider', trigger: 'on_hit', dice: '1d6', damageType: 'fire', cost });
const stance = { type: 'toggle', key: 'ash', name: 'Ash', options: [{ key: 'off', label: 'Off' }, { key: 'on', label: 'On' }], default: 'off', endsOnRest: true, action: 'bonus', cost: EMBER };
"""


@unittest.skipUnless(NODE, "needs node")
class OnTheSheet(unittest.TestCase):
    def test_the_price_is_said_and_taken(self):
        got = ask(SHEET + """
const [c, d] = hero('fighter', [rider(EMBER), pool]);
const [x] = acts.extrasFor(d);
const paid = acts.payExtras(c, d, [x]);
const [, after] = hero('fighter', [rider(EMBER), pool], paid.patch);
const [y] = acts.extrasFor(after);
const [r, rd] = hero('ranger', [rider({ slot: 1 })]);
const [z] = acts.extrasFor(rd);
const twice = acts.payExtras(r, rd, [z, { ...z, name: 'Two' }]);
const [, dry] = hero('ranger', [rider({ slot: 1 })], { slotState: { 1: 9, 2: 9 } });
console.log(JSON.stringify([[x.once, x.off, x.when], paid.patch.resourceState, paid.events.length, [y.off, y.when], acts.payExtras({ ...c, ...paid.patch }, after, [y]).error,
  [z.off, twice.patch.slotState], acts.extrasFor(dry)[0].off]));""")
        self.assertEqual(got[0], [True, False, "after a hit. Rolling with it spends 2 of the 3 Embers left, also when the total misses. Only a natural 1 spends nothing"])
        self.assertEqual(got[1]["Embers"], 1)
        self.assertEqual(got[2:5], [1, [True, "needs 2 Embers, and only 1 is left"], "Not enough Embers for Cinder"])
        self.assertEqual(got[5], [False, {"1": 2}])
        self.assertTrue(got[6])

    def test_two_boxes_of_one_feature_are_ticked_apart(self):
        got = ask(SHEET + """
const [, d] = hero('fighter', [rider(), rider(EMBER), rider(EMBER), pool]);
const all = acts.extrasFor(d);
console.log(JSON.stringify([new Set(all.map((x) => x.key)).size, all.map((x) => x.name)]));""")
        self.assertEqual(got, [3, ["Cinder"] * 3])

    def test_a_stance_is_paid_for_on_the_way_in_only(self):
        got = ask(SHEET + """
const [c, d] = hero('fighter', [stance, pool]);
const on = acts.setStance(c, d, 'ash', 'on');
const [c2, d2] = hero('fighter', [stance, pool], on.patch);
const off = acts.setStance(c2, d2, 'ash', 'off');
const [c3, d3] = hero('fighter', [stance, pool], { ...on.patch, ...off.patch });
console.log(JSON.stringify([on.patch.resourceState, off.patch.resourceState ?? null, acts.setStance(c3, d3, 'ash', 'on').error, acts.stanceSays(d.toggles.find((t) => t.key === 'ash'))]));""")
        self.assertEqual(got[0]["Embers"], 1)
        self.assertEqual(got[1:3], [None, "Not enough Embers"])
        self.assertIn("Entering it takes a Bonus Action and 2 Embers.", got[3])
        self.assertIn("counts no minutes", got[3])


BREW = {"id": "ash-guard", "name": "Ash Guard", "kind": "subclass", "class": "fighter", "ruleset": "2024", "features": [
    {"id": "cinder", "name": "Cinder Blow", "level": 3, "text": "A blow of cinders.", "effects": [
        {"type": "resource", "name": "Embers", "max": "2", "recharge": "long"},
        {"type": "damage_rider", "trigger": "on_hit", "dice": "1d6", "damageType": "fire", "cost": {"resource": "Embers", "amount": 1}},
        {"type": "toggle", "key": "ash", "name": "Ash", "default": "off", "endsOnRest": True, "action": "bonus",
         "options": [{"key": "off", "label": "Off"}, {"key": "on", "label": "On"}], "cost": {"resource": "Embers", "amount": 1}}]}]}


class InTheHand(Casting):
    def embers(self):
        return (self.kim().get("resourceState") or {}).get("Embers", 2)

    def blow(self, page):
        page.click("main button[aria-label='Roll Unarmed Strike']")
        box = page.locator(f"{SHUTTER} .extra", has_text="Cinder Blow")
        said = box.inner_text()
        if box.locator("input").is_enabled():
            box.locator("input").check()
            page.click(f"{SHUTTER} .f-main")
            page.wait_for_timeout(500)
        return said

    def attacks(self, luck):
        self.keep("homebrew", BREW)
        self.caster("fighter", 5, [], classes=[{"class": "fighter", "subclass": "ash-guard", "level": 5}])
        page = self.book(door="attacks")
        page.evaluate(FALLS, luck)                 # once a page: dice are drawn some at a time
        return page

    def test_a_natural_1_costs_nothing_and_the_box_says_that_no_other_miss_is_free(self):
        page = self.attacks(0)
        said = self.blow(page)
        self.assertIn("1 of the 2 Embers", said)
        self.assertIn("also when the total misses. Only a natural 1 spends nothing", said)
        self.told(page, "A natural 1 misses, so nothing was spent")
        self.assertEqual(self.embers(), 2)

    def test_a_hit_takes_the_price_and_an_empty_pool_shuts_the_box(self):
        page = self.attacks(0.6)
        for left in (1, 0):
            self.blow(page)
            self.assertEqual(self.embers(), left)
            page.wait_for_timeout(800)
        self.assertIn("no Embers left", self.blow(page))
        self.assertEqual(self.embers(), 0)



COST = {"resource": "Embers", "amount": 1}
FULL = {"id": "ash-guard", "name": "Ash Guard", "kind": "subclass", "class": "fighter", "ruleset": "2024", "features": [
    {"id": "cinder", "name": "Cinder Blow", "level": 3, "text": "A blow of cinders.", "effects": [
        {"type": "resource", "name": "Embers", "max": "4", "recharge": "long"},
        {"type": "damage_rider", "trigger": "on_hit", "dice": "2d8", "damageType": "fire"},
        {"type": "damage_rider", "trigger": "on_hit", "dice": "3d8", "damageType": "fire", "cost": COST}]},
    {"id": "scare", "name": "Ash Cloud", "level": 3, "text": "A cloud.", "effects": [
        {"type": "hit_effect", "save": {"ability": "wis", "dc": "str"}, "conditions": ["frightened"], "once": True, "cost": COST}]},
    {"id": "warm", "name": "Warm Coals", "level": 3, "text": "Coals.", "effects": [
        {"type": "self_help", "gives": "heal", "amount": "2d6 + 3", "when": "bonus", "cost": COST}]},
    {"id": "coat", "name": "Coat of Ash", "level": 3, "text": "A coat.", "effects": [{"type": "self_help", "gives": "temp", "amount": "level", "when": "kill"}]},
    {"id": "veil", "name": "Veil", "level": 3, "text": "A veil.", "effects": [
        {"type": "toggle", "key": "veil", "name": "Veil", "default": "off", "endsOnRest": True, "action": "bonus", "cost": COST,
         "options": [{"key": "off", "label": "Down"}, {"key": "on", "label": "Up"}]},
        {"type": "ac_bonus", "value": 2, "needsArmor": False, "requiresToggle": "veil:on"}]}]}


class PressedInTheBrowser(Casting):
    """Every button of a priced rule, pressed where a player presses it."""

    def embers(self):
        return (self.kim().get("resourceState") or {}).get("Embers", 4)

    def hero(self, door=None, **more):
        self.keep("homebrew", FULL)
        self.caster("fighter", 5, [], classes=[{"class": "fighter", "subclass": "ash-guard", "level": 5}], **more)
        return self.book(door=door)

    def press(self, page, name):
        page.click(f"main button[aria-label='Use {name}']")

    def test_a_save_on_a_hit_says_its_dc_and_takes_its_price_until_none_is_left(self):
        page = self.hero("features", hp={"current": 5, "max": 44, "temp": 0})
        self.assertIn("After a hit, once a turn: WIS save, DC 14, or frightened until the end of your next turn", page.inner_text("main"))
        for left in (3, 2, 1, 0):
            self.press(page, "Ash Cloud")
            self.came(self.embers, left)
            page.wait_for_timeout(500)
        self.told(page, "Ash Cloud used: WIS save, DC 14, or frightened")
        self.press(page, "Ash Cloud")
        self.told(page, "Not enough Embers")
        self.assertEqual((self.embers(), self.kim()["hp"]["current"]), (0, 5))

    def test_healing_is_rolled_written_down_and_paid_for(self):
        page = self.hero("features", hp={"current": 0, "max": 44, "temp": 0}, deathSaves={"successes": 1, "failures": 2})
        self.press(page, "Warm Coals")                 # each die shows a 4: see book()
        self.came(lambda: self.kim()["hp"]["current"], 11)
        self.assertEqual((self.embers(), self.kim()["deathSaves"]), (3, {"successes": 0, "failures": 0}))
        self.told(page, "Warm Coals: 11 Hit Points back")
        self.press(page, "Coat of Ash")
        self.came(lambda: self.kim()["hp"]["temp"], 5)
        self.told(page, "Coat of Ash: 5 temporary Hit Points")
        self.assertEqual((self.embers(), self.kim()["hp"]["current"]), (3, 11), "what is free takes nothing")
        page.wait_for_timeout(500)
        self.press(page, "Coat of Ash")
        self.told(page, "Temporary Hit Points do not add up")
        self.assertEqual(self.kim()["hp"]["temp"], 5)

    def test_at_full_hit_points_nothing_is_taken(self):
        page = self.hero("features", hp={"current": 44, "max": 44, "temp": 0})
        self.press(page, "Warm Coals")
        self.told(page, "You are at full Hit Points, so nothing was used")
        self.assertEqual((self.embers(), self.kim()["hp"]["current"]), (4, 44))

    def test_a_stance_with_a_price_is_paid_for_on_the_way_in(self):
        page = self.hero("features")
        stands = lambda: (self.kim().get("toggles") or {}).get("veil")
        self.assertIn("Entering it takes a Bonus Action and 1 Embers.", page.inner_text("main"))
        for way, now, left in (("Up", "on", 3), ("Down", "off", 3), ("Up", "on", 2)):
            page.click(f"main .stance button:text-is('{way}')")
            self.came(stands, now)
            self.assertEqual(self.embers(), left, way)
            self.until(page, "(w) => [...document.querySelectorAll('main .stance button')].find((b) => b.innerText === w).getAttribute('aria-pressed') === 'true'", way)
            page.wait_for_timeout(500)
        self.assertEqual(page.crashed, [])

    def test_a_stance_that_cannot_be_paid_for_stays_down(self):
        page = self.hero("features", resourceState={"Embers": 0})
        # Its price stands on lines of its own, under the buttons and not beside a gap.
        edges = page.evaluate("() => { const s = document.querySelector('main .stance .joined + small'); const r = document.createRange(); r.selectNodeContents(s); return [...r.getClientRects(), s.parentElement.getBoundingClientRect()].map((x) => Math.round(x.left)); }")
        self.assertEqual(len(set(edges)), 1, edges)
        page.click("main .stance button:text-is('Up')")
        self.told(page, "No Embers left")
        self.assertNotEqual((self.kim().get("toggles") or {}).get("veil"), "on")

    def test_the_free_dice_and_those_with_a_price_are_two_boxes(self):
        """They are of one feature and have one name. A tick on the free ones took the price as well."""
        page = self.hero("attacks")
        def ready(*boxes):
            page.click("main button[aria-label='Roll Unarmed Strike']")
            page.wait_for_selector(f"{SHUTTER} .extra")
            all_ = page.locator(f"{SHUTTER} .extra input")
            for i in boxes:
                all_.nth(i).check()
            on = [all_.nth(i).is_checked() for i in range(all_.count())]
            page.click(f"{SHUTTER} .f-main")
            page.wait_for_timeout(800)
            return on
        page.click("main button[aria-label='Roll Unarmed Strike']")
        names = page.locator(f"{SHUTTER} .extra input").evaluate_all("(l) => l.map((n) => n.getAttribute('aria-label'))")
        self.assertEqual(names, ["Cinder Blow, 2d8", "Cinder Blow, 3d8, with a price"])
        self.fits(page, f"{SHUTTER} .extras")
        page.keyboard.press("Escape")
        page.wait_for_selector(SHUTTER, state="detached")
        self.assertEqual((ready(0), self.embers()), ([True, False], 4))
        self.assertEqual((ready(1), self.embers()), ([True, True], 3), "the free ones are on every hit, so their box stays ticked")
        self.assertEqual((ready(), self.embers()), ([True, False], 3), "and the price is for one hit")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
