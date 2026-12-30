"""Making a thing with a tool (3.13): what it costs, how long it takes, and where it ends up.

The numbers are held to the price list by sums of this file's own: materials
are half the price, rounded down, and a day is each 10 GP or part of it, shared
by those who work on it. Then the sheet and the Deck in a browser.
"""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests.doors import check_page, hero_page, hub
from tests.test_items import NODE, ask, data
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

EQUIPMENT = data("compendium/equipment.json")
PRICES = {x["id"]: (x.get("bundle") or x)["costCp"] for kind in ("weapons", "armor", "gear") for x in EQUIPMENT[kind]}

START = """
const C = await import(app + 'core/crafting.js');
const feats = await import(app + 'core/feats.js');
const { toCopper } = await import(app + 'core/rules2024.js');
const equipment = await read('compendium/equipment.json');
const say = (x) => console.log(JSON.stringify(x));
const at = (day, campaignId = 'c') => ({ campaignId, day });
const sword = { name: 'Longsword', id: 'longsword', costCp: 1500, materialsCp: 750, days: 2 };
const row = { id: 'it-1', name: 'Longsword', kind: 'weapon', qty: 1 };
const kim = (gp = 31) => ({ id: 'kim', currency: { gp }, inventory: [{ id: 'rope', name: 'Rope', qty: 1 }] });
const begun = (now = at(12), more = {}) => C.begin(kim(), { made: sword, tool: "Smith's Tools", item: row, workers: 1, now, id: 'job', ...more });
const tried = (fn) => { try { fn(); return null; } catch (err) { return err.message; } };
"""


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class TheRules(unittest.TestCase):
    def test_every_thing_a_tool_makes_costs_half_and_takes_a_day_for_each_ten_gold(self):
        got = ask(START + """
const out = [];
for (const tool of feats.toolNames(equipment)) for (const made of feats.craftsOf(tool, equipment)) {
  if (!made.days) { out.push([tool, made.name, null, tried(() => C.begin({ id: 'k', currency: { gp: 500000 } }, { made, tool, item: { id: 'x', name: made.name }, workers: 1, now: at(3) }))]); continue; }
  const jobs = [1, 2, 3].map((workers) => C.begin({ id: 'k', currency: { gp: 500000 }, inventory: [] },
    { made, tool, item: { id: 'x', name: made.name, qty: 1 }, workers, now: at(3) }));
  out.push([tool, made.name, made.id, jobs.map((h) => h.making.paidCp), jobs.map((h) => h.making.days), jobs.map((h) => toCopper(h.currency))]);
}
say(out);""")
        priced = [r for r in got if r[2]]
        self.assertEqual(len(priced), 148)
        for tool, name, thing, paid, days, purse in priced:
            with self.subTest(tool=tool, name=name):
                price = PRICES[thing]
                # equipment.md:2194 "raw materials worth half its purchase cost (round down)"
                self.assertEqual(paid, [price // 2] * 3)
                self.assertEqual(purse, [50000000 - price // 2] * 3)
                # :2198 "divide its purchase cost in GP by 10 (round a fraction up to a day)"; :2206 for the potion
                alone = 1 if name == "Potion of Healing" else -(-price // 1000)
                # :2202 "Divide the time needed to create an item by the number of characters working on it"
                self.assertEqual(days, [alone, -(-alone // 2), -(-alone // 3)])
        by = {name: (paid[0], days) for _, name, thing, paid, days, _ in priced}
        # The book's own two examples, and the one the design draws.
        self.assertEqual(by["Plate Armor"], (75000, [150, 75, 50]))
        self.assertEqual(by["Heavy Crossbow"], (2500, [5, 3, 2]))
        self.assertEqual(by["Longsword"], (750, [2, 1, 1]))
        self.assertEqual(by["Potion of Healing"], (2500, [1, 1, 1]))
        # What the book gives no price is not begun, and says so in plain words.
        unpriced = [r for r in got if not r[2]]
        self.assertTrue(unpriced)
        for tool, name, _, why in unpriced:
            self.assertEqual(why, "The book gives no price for that, so it cannot be begun here.", (tool, name))

    def test_beginning_pays_once_and_writes_the_job(self):
        got = ask(START + """
const hero = kim();
const next = begun();
say({ job: next.making, purse: toCopper(next.currency), pack: next.inventory.length, was: [toCopper(hero.currency), hero.making ?? null],
  two: C.begin(kim(), { made: sword, tool: "Smith's Tools", item: row, workers: 2, now: at(12, null), id: 'job' }).making });""")
        self.assertEqual(got["job"], {"id": "job", "tool": "Smith's Tools", "name": "Longsword",
                                      "item": {"id": "it-1", "name": "Longsword", "kind": "weapon", "qty": 1},
                                      "paidCp": 750, "days": 2, "workers": 1, "done": 0, "since": 12, "campaignId": "c"})
        self.assertEqual((got["purse"], got["pack"], got["was"]), (3100 - 750, 1, [3100, None]))
        self.assertEqual((got["two"]["days"], got["two"]["workers"], got["two"]["campaignId"]), (1, 2, None))

    def test_too_little_coin_or_a_second_job_changes_nothing(self):
        got = ask(START + """
const poor = kim(7);
const busy = begun();
say([tried(() => C.begin(poor, { made: sword, tool: "Smith's Tools", item: row, workers: 1, now: at(12) })), JSON.stringify(poor) === JSON.stringify(kim(7)),
  tried(() => C.begin(busy, { made: sword, tool: "Smith's Tools", item: row, workers: 1, now: at(12) })), toCopper(busy.currency),
  ...[0, 1.5, '2', 10, null].map((workers) => tried(() => C.begin(kim(), { made: sword, tool: "Smith's Tools", item: row, workers, now: at(12) }))),
  tried(() => C.begin(kim(), { made: sword, tool: "Smith's Tools", item: row, workers: 1, now: null })),
  tried(() => C.begin(kim(), { made: sword, tool: "Smith's Tools", item: { name: 'Longsword' }, workers: 1, now: at(12) }))]);""")
        self.assertEqual(got[:4], ["You need 7 GP, 5 SP.", True, "Finish what you are making first.", 3100 - 750])
        self.assertEqual(got[4:9], ["That is not a number of people who can work on it."] * 5)
        self.assertEqual(got[9:], ["The day is not known, so nothing was begun.", "There is nothing to make."])

    def test_days_count_until_it_is_put_aside_and_again_when_it_goes_on(self):
        got = ask(START + """
const plate = { name: 'Plate Armor', id: 'plate-armor', costCp: 150000, materialsCp: 75000, days: 150 };
const hero = C.begin(kim(2000), { made: plate, tool: "Smith's Tools", item: { ...row, name: 'Plate Armor' }, workers: 2, now: at(12), id: 'job' });
const w = (h, day, where = 'c') => C.worked(h.making, at(day, where));
const aside = C.setAside(hero, at(15));
const on = C.goOn(aside, at(40));
const moved = C.goOn(hero, at(2, 'b'));
say({ days: hero.making.days, counts: [12, 13, 20, 87, 500].map((d) => w(hero, d)), done: [86, 87].map((d) => C.isDone(hero.making, at(d))),
  aside: [aside.making.done, aside.making.since, w(aside, 15), w(aside, 30), w(aside, 900)],
  on: [on.making.done, on.making.since, w(on, 40), w(on, 45)],
  // The day is turned back: nothing that was banked is lost, and no day is counted twice.
  back: [w(hero, 5), w(on, 20), w(on, 41)],
  // Another campaign's days are not this one's, and no campaign's nights are not a campaign's days.
  other: [w(hero, 99, 'b'), w(hero, 99, null), w(on, 99, 'b')],
  moved: [moved.making.campaignId, moved.making.since, moved.making.done, w(moved, 2, 'b'), w(moved, 5, 'b'), w(moved, 99, 'c')],
  same: [C.setAside(kim(), at(3)).making ?? null, C.goOn(kim(), at(3)).making ?? null, C.giveUp(kim()).making ?? null, C.worked(null, at(3)), C.isDone(null, at(3))] });""")
        self.assertEqual(got, {"days": 75, "counts": [0, 1, 8, 75, 75], "done": [False, True],
                               "aside": [3, None, 3, 3, 3], "on": [3, 40, 3, 8], "back": [0, 3, 4],
                               "other": [0, 0, 3], "moved": ["b", 2, 0, 0, 3, 0],
                               "same": [None, None, None, 0, False]})

    def test_giving_up_loses_the_materials(self):
        got = ask(START + """
const hero = begun();
const gone = C.giveUp(hero);
say([gone.making, toCopper(gone.currency), gone.inventory.map((i) => i.name), hero.making.id]);""")
        self.assertEqual(got, [None, 3100 - 750, ["Rope"], "job"])

    def test_it_lands_in_the_pack_once(self):
        got = ask(START + """
const hero = begun();
const early = C.land(hero, at(13));
const first = C.land(hero, at(14));
const again = C.land(first.hero, at(14));
// A copy of the hero from before the first landing, with the sword in the pack already.
const stale = C.land({ ...hero, inventory: first.hero.inventory }, at(14));
const arrows = C.land(C.begin(kim(), { made: { name: 'Arrows', id: 'arrow', costCp: 100, materialsCp: 50, days: 1 }, tool: "Woodcarver's Tools",
  item: { id: 'it-2', name: 'Arrow', kind: 'gear', qty: 20 }, workers: 1, now: at(0, null), id: 'j2' }), at(1, null));
say({ early: [early.landed, early.hero === hero], first: [first.landed, first.hero.making, first.hero.inventory.map((i) => [i.id, i.qty])],
  again: [again.landed, again.hero.inventory.length], stale: [stale.landed, stale.hero.making, stale.hero.inventory.length],
  arrows: [arrows.landed, arrows.hero.inventory.at(-1)], none: C.land(kim(), at(3)).landed,
  untouched: hero.inventory.length });""")
        sword = {"id": "it-1", "name": "Longsword", "kind": "weapon", "qty": 1}
        arrow = {"id": "it-2", "name": "Arrow", "kind": "gear", "qty": 20}
        self.assertEqual(got, {"early": [None, True], "first": [sword, None, [["rope", 1], ["it-1", 1]]],
                               "again": [None, 2], "stale": [None, None, 2], "arrows": [arrow, arrow], "none": None,
                               "untouched": 1})

    def test_a_job_is_held_to_the_book_before_anybody_lands_it_for_them(self):
        """`making` is the player's own field to write. What the DM's Deck lands and
        announces is a job the book has: this tool makes it, for these materials, in these days."""
        got = ask(START + """
const crafts = feats.craftsOf("Smith's Tools", equipment);
const job = begun().making;
const arrows = { ...job, tool: "Woodcarver's Tools", name: 'Arrows', paidCp: 50, days: 1, item: { id: 'a', name: 'Arrow', qty: 20 } };
const why = (j, list = crafts, able = true) => { const r = C.byTheBook(j, list, able); return r.made ? r.made.id : r.why; };
say([why(job), why({ ...job, workers: 2, days: 1 }), why({ ...job, workers: 3, days: 1 }),
  why({ ...job, paidCp: 0 }), why({ ...job, paidCp: 749 }), why({ ...job, days: 1 }), why({ ...job, workers: 4, days: 1 }), why({ ...job, workers: 1.5 }),
  why({ ...job, name: 'Plate Armor', paidCp: 0, days: 1 }), why({ ...job, name: 'Potion of Healing', paidCp: 2500, days: 1 }),
  why(job, crafts, false), why(job, []), why(null), why({ ...job, item: { ...job.item, qty: 20 } }),
  why(arrows, feats.craftsOf("Woodcarver's Tools", equipment)), why({ ...arrows, item: { ...arrows.item, qty: 500 } }, feats.craftsOf("Woodcarver's Tools", equipment)),
  C.manyOf({ note: 'Makes 20' }), C.manyOf({})]);""")
        self.assertEqual(got, [
            "longsword", "longsword", "longsword",
            "it paid 0 CP where the materials cost 7 GP, 5 SP", "it paid 7 GP, 4 SP, 9 CP where the materials cost 7 GP, 5 SP",
            "it says 1 day where the book takes 2", "that is not a number of people who can work on it", "that is not a number of people who can work on it",
            "it paid 0 CP where the materials cost 75 PP", "Smith's Tools do not make a Potion of Healing",
            "they are not proficient with Smith's Tools", "Smith's Tools do not make a Longsword", "there is no job",
            "it makes 20 where the book makes 1", "arrow", "it makes 500 where the book makes 20", 20, 1])

    def test_what_lands_for_a_job_may_be_the_books_own_row(self):
        """A job's `item` is what a browser wrote. Given the book's row, that is what goes into the pack, under the job's id."""
        got = ask(START + """
const forged = { ...begun().making, item: { id: 'it-9', name: 'Longsword', kind: 'weapon', qty: 1, ac: 25, damage: '9d12', effects: [{ type: 'ac_bonus', value: 5 }] } };
const hero = { ...kim(), making: forged };
const book = { id: 'other', name: 'Longsword', kind: 'weapon', qty: 1, damage: '1d8', costCp: 1500 };
const a = C.land(hero, at(14), book);
const b = C.land(hero, at(14));
say([a.landed, a.hero.inventory.at(-1), a.hero.making, b.landed.ac, C.land(hero, at(13), book).landed, C.land(a.hero, at(14), book).landed,
  C.plainRow(forged), C.plainRow({ item: { id: 7, name: ['x'] }, name: 'A thing' }), C.plainRow({ id: 'j', item: { id: 'i', qty: 1e9 } })]);""")
        row = {"id": "it-9", "name": "Longsword", "kind": "weapon", "qty": 1, "damage": "1d8", "costCp": 1500}
        self.assertEqual(got, [row, row, None, 25, None, None,
                               {"id": "it-9", "name": "Longsword", "kind": "gear", "qty": 1, "equipped": False, "costCp": 0},
                               {"id": "made-job", "name": "A thing", "kind": "gear", "qty": 1, "equipped": False, "costCp": 0},
                               {"id": "i", "name": "Something made", "kind": "gear", "qty": 1, "equipped": False, "costCp": 0}])

    def test_a_thing_made_for_nothing_names_no_price(self):
        """A Candle costs 1 CP, so half of it rounded down is nothing: "0 CP" was what the Story said."""
        got = ask(START + """
const events = await import(app + 'core/events.js');
say([events.describe('making_begun', { name: 'Candle', priceCp: 0, days: 1 }), events.describe('making_begun', { name: 'Candle', days: 1 }),
  events.describe('making_begun', { name: 'Sickle', priceCp: 50, days: 1 })]);""")
        self.assertEqual(got, ["Began making a Candle: 1 day", "Began making a Candle: 1 day", "Began making a Sickle: 5 SP, 1 day"])

    def test_the_words_for_a_thing(self):
        got = ask(START + """
say([['Longsword', 1], ['Arrows', 20], ['Rations', 1], ['Antitoxin', 1], ['Magnifying Glass', 1]].map(([name, qty]) => C.aThing(name, qty)));""")
        self.assertEqual(got, ["a Longsword", "20 Arrows", "Rations", "an Antitoxin", "a Magnifying Glass"])

    def test_the_shop_still_makes_change_as_it_did(self):
        got = ask(START + """
const { subtractCoins } = await import(app + 'core/rules2024.js');
say([subtractCoins({ gp: 31 }, 750), subtractCoins({ pp: 1, gp: 2, ep: 1, sp: 3, cp: 4 }, 1), subtractCoins({ gp: 1 }, -250)]);""")
        self.assertEqual(got, [{"pp": 2, "gp": 3, "ep": 0, "sp": 5, "cp": 0}, {"pp": 1, "gp": 2, "ep": 0, "sp": 8, "cp": 3},
                               {"pp": 0, "gp": 3, "ep": 0, "sp": 5, "cp": 0}])

    def test_the_story_says_it_in_good_words(self):
        """"Began making a Arrows" was what the Story said of anything named in the plural."""
        got = ask(START + """
const events = await import(app + 'core/events.js');
say([['Longsword', 1500, 2], ['Arrows', 100, 1], ['Antitoxin', 5000, 5]].flatMap(([name, priceCp, days]) =>
  [events.describe('making_begun', { name, priceCp, days }), events.describe('making_done', { name })]));""")
        self.assertEqual(got, ["Began making a Longsword: 15 GP, 2 days", "Finished a Longsword",
                               "Began making Arrows: 1 GP, 1 day", "Finished Arrows",
                               "Began making an Antitoxin: 50 GP, 5 days", "Finished an Antitoxin"])


SMITH = {"classes": [{"class": "monk", "subclass": None, "level": 1}], "choices": {"tool-monk": "smith-s-tools"}}
CARVER = {"classes": [{"class": "monk", "subclass": None, "level": 1}], "choices": {"tool-monk": "woodcarver-s-tools"}}
MAKING = "main .making"
JOB = {"id": "job", "tool": "Smith's Tools", "name": "Longsword", "paidCp": 750, "days": 2, "workers": 1, "done": 0,
       "since": 10, "campaignId": "c", "item": {"id": "it-made", "name": "Longsword", "kind": "weapon", "qty": 1, "costCp": 1500}}


class Making(Screens):
    def sheet(self, who, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 31}, "inventory": [], **who, **more})
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        self.tools(page)
        return page

    def tools(self, page):
        hero_page(page, "checks")
        check_page(page, "Tools")

    def kim(self):
        return self.disk("characters", "kim")

    def makes(self, page, tool):
        page.locator(f"details[data-keep=\"tool:{tool}\"] > summary").click()
        inner = page.locator(f"details[data-keep=\"tool:{tool}:makes\"]")
        inner.locator("summary").click()
        return inner

    def swords(self):
        return [i for i in self.kim().get("inventory", []) if i["name"] == "Longsword"]

    def no_campaign(self):
        (self.sandbox.data / "campaigns" / "c.json").unlink()


class OnTheSheet(Making):
    def test_it_is_begun_paid_for_and_the_dm_is_told(self):
        page = self.sheet(SMITH)
        inner = self.makes(page, "Smith's Tools")
        inner.locator("button[aria-label='Make a Longsword']").click()
        self.shows(page, "Make a Longsword", ".action-sheet")
        self.shows(page, "7 GP, 5 SP of materials and 2 days with Smith's Tools. You have 31 GP.", ".action-sheet")
        self.shows(page, "Whoever helps must be proficient with Smith's Tools. The DM says whether the materials can be had here.", ".action-sheet")
        self.assertEqual(page.locator(".action-sheet .make-who button").all_inner_texts(),
                         ["Just me, 2 days", "Two of us, 1 day", "Three, 1 day: only if the DM allows it"])
        self.press(page, "Two of us, 1 day", ".action-sheet")
        self.shows(page, "7 GP, 5 SP of materials and 1 day with Smith's Tools.", ".action-sheet")
        self.press(page, "Just me, 2 days", ".action-sheet")
        self.press(page, "Pay 7 GP, 5 SP and begin", ".action-sheet")
        self.came(lambda: (self.kim().get("making") or {}).get("name"), "Longsword")
        job = self.kim()["making"]
        self.assertEqual({k: job[k] for k in ("tool", "paidCp", "days", "workers", "done", "since", "campaignId")},
                         {"tool": "Smith's Tools", "paidCp": 750, "days": 2, "workers": 1, "done": 0, "since": 12, "campaignId": "c"})
        self.assertEqual((job["item"]["name"], job["item"]["qty"], job["item"]["kind"]), ("Longsword", 1, "weapon"))
        # The shop's own change: 23 GP 5 SP, the tens of gold as platinum.
        self.assertEqual(self.kim()["currency"], {"pp": 2, "gp": 3, "ep": 0, "sp": 5, "cp": 0})
        self.assertEqual(self.swords(), [])
        self.shows(page, "Making a Longsword, 0 of 2 days", MAKING)
        self.shows(page, "Every day that goes by counts as 8 hours of work, until you put it aside.", MAKING)
        self.assertEqual(page.locator(f"{MAKING} button").all_inner_texts(), ["Put it aside", "Give it up"])
        self.assertEqual(page.locator(f"{MAKING} input").count(), 0)
        # One thing at a time.
        self.shows(page, "Finish what you are making first.", "details[data-keep=\"tool:Smith's Tools:makes\"]")
        self.assertEqual(inner.locator("button").count(), 0)
        self.came(lambda: [(e["characterId"], e.get("campaignId"), e["payload"]) for e in self.story("making_begun")],
                  [("kim", "c", {"name": "Longsword", "item": "Longsword", "tool": "Smith's Tools", "days": 2, "workers": 1,
                                 "priceCp": 750, "day": 12})])
        self.assertEqual(page.crashed, [])

    def test_too_little_coin_begins_nothing(self):
        page = self.sheet(SMITH, currency={"gp": 7})
        self.makes(page, "Smith's Tools").locator("button[aria-label='Make a Longsword']").click()
        self.shows(page, "You need 7 GP, 5 SP.", ".action-sheet")
        self.assertTrue(page.is_disabled(".action-sheet button:text-is('Pay 7 GP, 5 SP and begin')"))
        self.press(page, "Cancel", ".action-sheet")
        self.assertEqual((self.kim().get("making"), self.kim()["currency"], self.story("making_begun")), (None, {"gp": 7}, []))

    def test_giving_it_up_is_asked_and_the_materials_are_spent(self):
        page = self.sheet(SMITH, making={**JOB, "since": 12}, currency={"gp": 23, "sp": 5})
        self.shows(page, "Making a Longsword, 0 of 2 days", MAKING)
        self.press(page, "Give it up", MAKING)
        self.shows(page, "The materials are spent. Give up the Longsword?", ".action-sheet")
        self.press(page, "Cancel", ".action-sheet")
        self.assertEqual(self.kim()["making"]["id"], "job")
        self.press(page, "Give it up", MAKING)
        self.press(page, "Give it up", ".action-sheet")
        self.came(lambda: self.kim().get("making"), None)
        self.assertEqual((self.kim()["currency"], self.swords()), ({"gp": 23, "sp": 5}, []))
        page.wait_for_selector(MAKING, state="detached")
        self.assertEqual(page.crashed, [])

    def test_a_long_rest_is_a_day_with_no_campaign_and_arrows_are_twenty(self):
        self.no_campaign()
        page = self.sheet(CARVER)
        self.makes(page, "Woodcarver's Tools").locator("button[aria-label='Make 20 Arrows']").click()
        self.shows(page, "5 SP of materials and 1 day with Woodcarver's Tools.", ".action-sheet")
        self.press(page, "Pay 5 SP and begin", ".action-sheet")
        self.shows(page, "Making 20 Arrows, 0 of 1 day", MAKING)
        self.shows(page, "Every long rest counts as a day of work, until you put it aside.", MAKING)
        self.assertEqual((self.kim()["making"]["campaignId"], self.kim()["making"]["since"]), (None, 0))
        hub(page)
        page.click("[data-door='rest']")
        self.press(page, "Long rest", ".action-sheet")
        self.came(lambda: self.kim().get("restDay"), 1)
        page.click(".sheet-x")
        hero_page(page, "checks")
        # Nothing lands by itself: nobody turned a day.
        self.assertEqual(self.kim()["inventory"], [])
        self.shows(page, "Making 20 Arrows, 1 of 1 day", MAKING)
        self.assertEqual(page.locator(f"{MAKING} button").all_inner_texts(), ["Put it in my pack"])
        self.press(page, "Put it in my pack", MAKING)
        self.came(lambda: self.kim().get("making"), None)
        self.assertEqual([(i["name"], i["qty"]) for i in self.kim()["inventory"]], [("Arrow", 20)])
        self.came(lambda: [e["payload"]["name"] for e in self.story("making_done")], ["Arrows"])
        page.wait_for_selector(MAKING, state="detached")
        self.assertEqual(page.crashed, [])


class WithTheDeck(Making):
    def test_the_days_the_dm_turns_are_counted_and_the_deck_lands_it(self):
        page = self.sheet(SMITH, making={**JOB, "since": 12}, currency={"gp": 23, "sp": 5})
        self.shows(page, "Making a Longsword, 0 of 2 days", MAKING)
        desk = self.open("dm-deck", role="dm")
        self.shows(desk, "Being made: Kim Ironhand, a Longsword, 0 of 2 days")
        self.press(desk, "Advance the day")
        self.came(lambda: self.disk("campaigns", "c")["day"], 13)
        self.shows(page, "Making a Longsword, 1 of 2 days", MAKING)
        self.shows(desk, "Being made: Kim Ironhand, a Longsword, 1 of 2 days")
        # "Not today": put aside, a day goes by and counts nothing.
        self.press(page, "Put it aside", MAKING)
        self.came(lambda: (self.kim()["making"]["done"], self.kim()["making"]["since"]), (1, None))
        self.shows(desk, "Being made: Kim Ironhand, a Longsword, put aside at 1 of 2 days")
        self.press(desk, "Advance the day")
        self.came(lambda: self.disk("campaigns", "c")["day"], 14)
        self.shows(page, "Making a Longsword, 1 of 2 days", MAKING)
        self.shows(page, "Put aside. No day counts until you go on with it.", MAKING)
        self.assertEqual(page.locator(f"{MAKING} button").all_inner_texts(), ["Go on with it", "Give it up"])
        self.press(page, "Go on with it", MAKING)
        self.came(lambda: (self.kim()["making"]["done"], self.kim()["making"]["since"]), (1, 14))
        self.assertEqual(self.swords(), [])
        self.press(desk, "Advance the day")
        self.came(lambda: self.kim().get("making"), None)
        self.assertEqual([(i["id"], i["qty"]) for i in self.swords()], [("it-made", 1)])
        self.told(desk, "Kim Ironhand has finished a Longsword. It is in their pack.")
        self.came(lambda: [(e["characterId"], e["campaignId"], e["payload"]["name"], e["payload"]["day"]) for e in self.story("making_done")],
                  [("kim", "c", "Longsword", 15)])
        page.wait_for_selector(MAKING, state="detached")
        desk.wait_for_function("() => !document.body.innerText.includes('Being made')")
        self.assertEqual(page.crashed + desk.crashed, [])

    def test_the_deck_and_the_sheet_at_once_give_one(self):
        # Done already: the day was turned somewhere that did not land it.
        page = self.sheet(SMITH, making=JOB, currency={"gp": 23, "sp": 5})
        self.shows(page, "Making a Longsword, 2 of 2 days", MAKING)
        desk = self.open("dm-deck", role="dm")
        desk.wait_for_selector("button:text-is('Advance the day')")
        desk.evaluate("() => { [...document.querySelectorAll('button')].find((b) => b.textContent === 'Advance the day').click(); }")
        page.evaluate("() => { document.querySelector('main .making button')?.click(); }")
        self.came(lambda: self.kim().get("making"), None)
        self.came(lambda: self.disk("campaigns", "c")["day"], 13)
        desk.wait_for_timeout(800)
        self.assertEqual([i["id"] for i in self.swords()], ["it-made"])
        self.assertLessEqual(len(self.story("making_done")), 1)
        self.assertEqual(page.crashed + desk.crashed, [])

    def test_at_a_table_the_player_begins_and_the_dms_day_lands_it(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 31}, "inventory": [], **SMITH})
        self.host()
        phone = self.open("sheet", token=self.seat("Kim", "kim"))
        desk = self.open("dm-deck", role="dm", token=self.dm)
        self.tools(phone)
        self.makes(phone, "Smith's Tools").locator("button[aria-label='Make a Sickle']").click()
        self.press(phone, "Pay 5 SP and begin", ".action-sheet")
        self.shows(phone, "Making a Sickle, 0 of 1 day", MAKING)
        self.came(lambda: [(e["characterId"], e["payload"]["name"], e["payload"]["priceCp"]) for e in self.story("making_begun")],
                  [("kim", "Sickle", 50)])
        self.shows(desk, "Being made: Kim Ironhand, a Sickle, 0 of 1 day")
        self.press(desk, "Advance the day")
        self.came(lambda: self.kim().get("making"), None)
        self.assertEqual([(i["name"], i["qty"]) for i in self.kim()["inventory"]], [("Sickle", 1)])
        self.told(desk, "Kim Ironhand has finished a Sickle. It is in their pack.")
        self.came(lambda: [e["payload"]["name"] for e in self.story("making_done")], ["Sickle"])
        # The phone hears of it: the line is gone, and the tool offers its things again.
        phone.wait_for_selector(MAKING, state="detached")
        self.assertEqual(phone.crashed + desk.crashed, [])

    def test_another_campaigns_days_count_nothing_until_it_goes_on(self):
        page = self.sheet(SMITH, making={**JOB, "campaignId": "other", "since": 1, "done": 1})
        self.shows(page, "Making a Longsword, 1 of 2 days", MAKING)
        self.shows(page, "It was begun in another campaign. No day counts here until you go on with it.", MAKING)
        self.press(page, "Go on with it", MAKING)
        self.came(lambda: (self.kim()["making"]["campaignId"], self.kim()["making"]["since"], self.kim()["making"]["done"]), ("c", 12, 1))
        self.shows(page, "Every day that goes by counts as 8 hours of work", MAKING)
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
