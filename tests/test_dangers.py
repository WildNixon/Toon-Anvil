"""What a place does to somebody: what the file holds, how the dice of a fall, a
trap and a breath are counted, and the box "Dangers and moves" on the DM's Screen
with a player's phone beside it. The app rolls, and nothing lands by itself.
"""
from __future__ import annotations

import unittest

from tests._harness import table  # noqa: F401  (puts tools/ on the path)
from tests.test_items import NODE, ask, data
from tests.test_v37_fight import Table, setUpModule, shoot, tearDownModule  # noqa: F401  (the browser is lent)
from tools import giving

FILE = data("dangers.json")
DANGERS = FILE["dangers"]
RULES = {r["id"]: r for r in data("table-rules.json")["rules"]}
CORE = "const D = await import(app + 'core/dangers.js'); const file = await read('dangers.json'); const say = (x) => console.log(JSON.stringify(x));"


class TheFile(unittest.TestCase):
    def test_every_rule_has_its_own_and_no_other(self):
        want = {i for i, r in RULES.items() if "dm:danger" in r.get("hooks", [])}
        self.assertEqual({d["rule"] for d in DANGERS}, want)
        self.assertEqual(len({d["id"] for d in DANGERS}), len(DANGERS))

    def test_plain_words(self):
        for d in DANGERS:
            for text in [d["name"], d.get("says", ""), d.get("made", ""), d.get("failed", ""), d.get("lay", {}).get("says", ""), *(c["says"] for c in d.get("calls", []))]:
                with self.subTest(text):
                    self.assertLess(len(text), 300)
                    self.assertNotRegex(text, r"[;!–—]| - ")

    def test_each_does_something_with_numbers_that_can_be(self):
        for d in DANGERS:
            with self.subTest(d["id"]):
                self.assertTrue(any(k in d for k in ("hurt", "lay", "tired", "calls", "feet", "thing", "breath", "tiers")))
                for dc in [d.get("save", {}).get("dc", 10), *(t.get("dc", 10) for t in d.get("tiers", [])), *(c["dc"] for c in d.get("calls", []))]:
                    self.assertTrue(5 <= dc <= 30, dc)
                for h in [*d.get("hurt", []), *(h for t in d.get("tiers", []) for h in t.get("hurt", []))]:
                    self.assertIn(h["type"], giving.DAMAGE)
                    self.assertRegex(h["dice"], r"^(\d{1,2}d(4|6|8|10|12)([+-]\d+)?|\d+)$")

    @unittest.skipUnless(NODE, "needs node")
    def test_the_server_takes_every_effect_and_every_check_can_be_called(self):
        laid, calls = ask(CORE + """const C = await import(app + 'core/checks.js'); const F = await import(app + 'core/feats.js'); const { cryptoRng } = await import(app + 'core/rng.js'); const eq = await read('compendium/equipment.json');
          say([file.dangers.filter((d) => d.lay).map((d) => [d.id, D.happens(d, { rng: cryptoRng('t') }).lay]),
            file.dangers.flatMap((d) => (d.calls || []).map((c) => [d.id, c.ask, C.askWords(c.ask, eq), Boolean(c.ask.tool ? F.toolFacts(c.ask.tool, eq) : c.ask.save || c.ask.ability || C.usualAbility(c.ask, eq))]))])""")
        for rid, lay in laid:
            with self.subTest(rid):
                got = giving.own_effect({k: lay[k] for k in ("name", "says", "rules", "harm") if k in lay})
                self.assertEqual(got["rules"], lay.get("rules") or [])
                self.assertEqual(giving.plain_time(lay["time"]), lay["time"])
        for rid, one, words, known in calls:
            with self.subTest(rid, ask=one):
                self.assertTrue(known, "the app knows what to roll")
                self.assertNotIn("undefined", words)


@unittest.skipUnless(NODE, "needs node")
class HowItIsCounted(unittest.TestCase):
    def test_a_fall(self):
        got = ask(CORE + "say([[9, 20], [10, 20], [35, 20], [200, 20], [900, 20], [900, 30]].map((x) => D.fallDice(...x)))")
        self.assertEqual(got, [0, 1, 3, 20, 20, 30])

    def test_half_is_half_of_the_sum_rounded_down(self):
        got = ask(CORE + """const half = (...n) => D.halfOf(n.map((amount) => ({ amount, type: 'fire' }))).map((p) => p.amount); say([half(7), half(3, 3), half(1, 4), half(1), half(5, 5, 5)])""")
        self.assertEqual([sum(x) for x in got], [3, 3, 2, 0, 7])
        self.assertTrue(all(n >= 0 for x in got for n in x))

    def test_a_breath_a_blow_and_a_thing(self):
        got = ask(CORE + """say([[-3, -1, 0, 2].map(D.breathSays), [[{ nat: 20, total: 5 }, 30], [{ nat: 1, total: 40 }, 10], [{ nat: 9, total: 15 }, 15], [{ nat: 9, total: 14 }, 15]].map((x) => D.strikes(...x)),
          [[5, 'fire'], [5, 'poison'], [2, 'fire'], [50, '']].map((x) => D.thingAfter({ hp: 10, least: 3 }, ...x)), D.thingOf(file, { material: 'iron', size: 'small', weak: false })])""")
        self.assertEqual(got[0], ["30 seconds", "30 seconds", "1 minute", "3 minutes"])
        self.assertEqual(got[1], [True, False, True, False])
        self.assertEqual(got[2], [5, 10, 10, 0])
        self.assertEqual(got[3]["ac"], 19)

    def test_harder_by_the_hour_and_by_the_tier(self):
        got = ask(CORE + """const t = { save: { ability: 'dex', dc: 1 }, tiers: [{ dc: 10, hurt: [1] }, { dc: 15, hurt: [2] }], calls: [{ asSave: true, dc: 1 }, { dc: 12 }] };
          const h = D.hardAs(t, { tier: 1 }); say([h.save.dc, h.hurt, h.calls.map((c) => c.dc), D.hardAs({ save: { dc: 11 }, climbs: 'hour' }, { hour: 4 }).save.dc])""")
        self.assertEqual(got, [15, [2], [15, 12], 14])

    def test_the_form_says_the_same_as_what_it_was_filled_with(self):
        got = ask(CORE + """const f = { ...D.newForm('traps'), name: 'Glue floor', ability: 'str', dc: '14', dice: 'd6', leaves: 'Restrained', lasts: '60', calls: [{ says: 'Pull free', ask: 'skill:athletics', dc: '12' }, { says: ' ', ask: 'save:dex', dc: 'x' }] };
          const one = D.dangerFrom(f).danger; const again = D.dangerFrom(D.formOf({ ...one, id: 'x', own: true })).danger;
          say([one, JSON.stringify(one) === JSON.stringify(again), D.plain(one), [{ name: '' }, { dc: '0' }, { dice: 'lots' }, { dice: '', leaves: '', calls: [] }].map((x) => Boolean(D.dangerFrom({ ...f, ...x }).wrong)),
            file.dangers.filter(D.plain).filter((d) => D.dangerFrom(D.formOf(d, true)).wrong).map((d) => d.id)])""")
        self.assertEqual(got[0]["hurt"], [{"dice": "1d6", "type": "bludgeoning"}])
        self.assertEqual(got[0]["lay"]["time"], {"minutes": 60})
        self.assertEqual(len(got[0]["calls"]), 1)
        self.assertEqual(got[1:], [True, True, [True] * 4, []])


ALL = {i: {"on": True} for i, r in RULES.items() if "dm:danger" in r.get("hooks", [])}
FOLD = "[data-keep='scr:fold:danger']"


class AtTheTable(Table):
    def lay(self, rules, **dm):
        got = self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 8, "set": rules, "own": []}}, token=self.dm)
        self.assertEqual(got.status // 100, 2, got.raw)
        if dm:
            self.keep("rules-dm", {"id": "c", **dm})

    def screen(self, tab="campaign", width=1280):
        dm = self.open("dm-screen", role="dm", token=self.dm)
        dm.set_viewport_size({"width": width, "height": 900})
        dm.evaluate("(t) => { location.hash = `#dm-screen/${t}`; }", tab)
        dm.wait_for_selector(FOLD)
        if dm.locator(f"{FOLD}:not([open])").count():
            dm.click(f"{FOLD} > summary")
        return dm

    def choose(self, dm, label, *who):
        dm.select_option("[data-keep='danger:what']", label=label)
        for w in who:
            dm.check(f"[data-keep='danger:who:hero:{w}']")

    def hp(self, hero="kim"):
        return self.disk("characters", hero)["hp"]["current"]

    def name(self, rule, **has):
        return next(d for d in DANGERS if d["rule"] == rule and all(d.get(k) == v for k, v in has.items()))["name"]

    def test_a_fall_hurts_and_lands_them_prone_once(self):
        self.lay({"falling": {"on": True}})
        dm = self.screen()
        fall = next(d for d in DANGERS if d.get("feet"))
        was = self.hp(), self.hp("ann")
        self.choose(dm, fall["name"], "kim", "ann")
        dm.fill("[data-keep='danger:feet']", "10")
        dm.click("[data-keep='danger:happen']")
        self.shows(dm, "bludgeoning", ".danger-came")
        shoot(dm, "danger-fall", ".danger-came")
        self.assertEqual((self.hp(), self.hp("ann")), was, "it is rolled, and nothing has landed")
        n = int(dm.inner_text(".danger-came [role='status']").split(":")[1].split()[0])
        one = dm.locator(".danger-each li", has_text="Kim").locator("button").first
        one.dblclick()
        self.came(self.hp, was[0] - n)
        self.shows(dm, f"{n} landed", ".danger-each")
        dm.wait_for_timeout(300)
        self.assertEqual(self.hp(), was[0] - n, "a second tap on it does nothing more")
        self.assertEqual(self.hp("ann"), was[1])
        self.assertIn("Prone", [r.get("condition") for e in self.disk("characters", "kim").get("effects", []) for r in e.get("rules", [])])

    def test_a_trap_is_half_for_who_made_it_and_no_seat_reads_of_it(self):
        trap = {"id": "dgr-mine", "rule": "traps", "name": "The velvet jaw", "says": "It bites.", "save": {"ability": "dex", "dc": 13}, "half": True, "hurt": [{"dice": "2d4", "type": "piercing"}]}
        self.lay({"traps": {"on": True, "secret": True}}, dangers=[trap])
        phone = self.open("sheet", role="player", token=self.kim)
        dm = self.screen()
        self.choose(dm, "The velvet jaw", "kim", "ann")
        dm.click("[data-keep='danger:happen']")
        self.shows(dm, "piercing", ".danger-came")
        n = int(dm.inner_text(".danger-came [role='status']").split(":")[1].split()[0])
        was = self.hp(), self.hp("ann")
        dm.click("button[aria-label^='Failed it: Kim']")
        dm.click("button[aria-label^='Made it: Ann']")
        self.came(lambda: (self.hp(), self.hp("ann")), (was[0] - n, was[1] - n // 2))
        for path in ("campaigns/c", "characters", "rules-dm", "events", "sync"):
            self.assertNotIn(b"velvet jaw", self.get(f"/api/{path}", token=self.kim).raw, path)
        self.assertNotIn("velvet", phone.inner_text("body"))

    def test_in_a_fight_it_reaches_a_foe_and_the_save_is_asked_filled_in(self):
        trap = {"id": "dgr-mine", "rule": "traps", "name": "The velvet jaw", "save": {"ability": "dex", "dc": 13}, "half": True, "hurt": [{"dice": "2d4", "type": "piercing"}],
                "lay": {"name": "The velvet jaw", "says": "You are Restrained.", "rules": [{"type": "condition", "condition": "Restrained"}], "harm": True, "time": {"minutes": 1}}}
        self.lay({"traps": {"on": True}}, dangers=[trap])
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        dm.evaluate("() => { location.hash = '#dm-screen/combat'; }")
        dm.wait_for_selector(FOLD)
        if dm.locator(f"{FOLD}:not([open])").count():
            dm.click(f"{FOLD} > summary")
        foe = lambda: next(c for c in self.shared()["combatants"] if c["kind"] != "pc")  # noqa: E731
        was = foe()["hp"]
        self.choose(dm, "The velvet jaw")
        dm.check(f"[data-keep='danger:who:row:{foe()['id']}']")
        dm.click("[data-keep='danger:happen']")
        self.shows(dm, "piercing", ".danger-came")
        n = int(dm.inner_text(".danger-came [role='status']").split(":")[1].split()[0])
        dm.click("button[aria-label^='Failed it: Goblin']")
        self.came(lambda: foe()["hp"], max(0, was - n))
        self.came(lambda: [e["name"] for e in (self.shared().get("effects") or {}).get(foe()["id"], [])], ["The velvet jaw"])
        dm.click("[data-keep='danger:ask']")
        call = dm.evaluate("async () => { const c = (await import('/modes/dm/runner.js')).state.call; return c && c.ability; }")
        self.shows(dm, "The velvet jaw", "main")
        self.assertIn(call, (None, "dex"))
        self.assertEqual(dm.input_value("input[type='number'][value='13'], [data-keep^='call:dc']"), "13")
        shoot(dm, "danger-fight")

    def test_no_air_tires_and_a_breath_gives_it_back(self):
        self.lay({"suffocation": {"on": True}})
        dm = self.screen()
        self.choose(dm, next(d for d in DANGERS if d.get("eases"))["name"], "kim")
        for n in (1, 2):
            dm.click("[data-keep='danger:happen']")
            dm.locator(".danger-each button").first.click()
            self.came(lambda: self.disk("characters", "kim").get("exhaustion"), n)
        dm.click("[data-keep='danger:air:kim']")
        self.came(lambda: self.disk("characters", "kim").get("exhaustion"), 0)
        # The file is written before the screen is drawn again, so wait for the screen.
        dm.wait_for_selector("[data-keep='danger:air:kim']", state="detached", timeout=15000)

    def test_a_door_is_broken_and_poison_does_nothing_to_it(self):
        self.lay({"objects": {"on": True}})
        dm = self.screen()
        self.choose(dm, next(d for d in DANGERS if d.get("thing"))["name"])
        dm.fill("[data-keep='danger:thing']", "The cellar door")
        dm.click("[data-keep='danger:count']")
        self.shows(dm, "The cellar door", ".table-came")
        blow, kind, hit = ("[data-keep^='thing:%s']" % k for k in ("blow", "type", "hit"))
        dm.fill(blow, "500")
        dm.select_option(kind, "poison")
        dm.click(hit)
        self.assertNotIn("broken", dm.inner_text(".table-came"))
        dm.fill(blow, "500")
        dm.select_option(kind, "")
        dm.click(hit)
        self.shows(dm, "The cellar door: broken", ".table-came")

    def test_everything_on_a_small_screen_and_one_of_the_dms_own(self):
        self.lay(ALL)
        dm = self.screen(width=360)
        self.assertEqual(dm.locator("[data-keep='danger:what'] option").count(), len(DANGERS) + 1)
        for d in DANGERS:
            dm.select_option("[data-keep='danger:what']", d["id"])
            self.assertLessEqual(dm.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0, d["id"])
            self.assertNotRegex(dm.inner_text(FOLD), r"\[object|undefined|NaN|null", d["id"])
        shoot(dm, "danger-small", ".danger-pick")
        dm.evaluate("() => { location.hash = '#dm-mechanics'; }")
        dm.wait_for_selector(".mech-tabs")
        dm.evaluate("() => { location.hash = '#dm-mechanics/traps'; }")
        dm.wait_for_timeout(400)
        if not dm.locator("button:text-is('Write one of your own')").count():
            dm.click("button:text-is('All rules')")
            fam = dm.locator(".mech-family", has=dm.locator(".mech-row[data-rule='traps']"))
            if not fam.count():
                name = next(f["name"] for f in data("table-rules.json")["families"] if f["id"] == RULES["traps"]["family"])
                dm.locator(".mech-family", has=dm.locator(f".mech-name:text-is('{name}')")).locator("> summary").click()
            dm.click(".mech-row[data-rule='traps']")
        dm.click("button:text-is('Write one of your own')")
        dm.fill("[data-keep='dgr:name']", "Glue floor")
        dm.click("button:text-is('Keep it')")
        self.shows(dm, "Say what it does", ".mech-form")
        dm.select_option("[data-keep='dgr:leaves']", "Restrained")
        self.assertEqual(dm.input_value("[data-keep='dgr:name']"), "Glue floor")
        dm.click("button:text-is('Keep it')")
        self.came(lambda: [d["name"] for d in self.disk("rules-dm", "c").get("dangers", [])], ["Glue floor"])
        self.shows(dm, "Glue floor", ".mech-side")
        shoot(dm, "danger-own")


if __name__ == "__main__":
    unittest.main()
