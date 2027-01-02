"""A deed is what happened while the DM ran the game, and the DM's word for it.

Rules: core/deeds.js, asked in Node. The DM's notice (ui/deeds-desk.js) and the
player's announcement (ui/moments.js): in browsers, at one table.
"""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests.test_closest_class import NODE, ask
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


def line(n, type_, day=1, **payload):
    return {"id": f"e{n}", "ts": f"2026-03-{day:02d}T12:{n // 60:02d}:{n % 60:02d}.000Z", "type": type_, "payload": payload}


@unittest.skipUnless(NODE, "Node is not installed")
class Rules(unittest.TestCase):
    def earned(self, *lines):
        lines = [line(n, type_, **payload) for n, (type_, payload) in enumerate(lines)]
        return ask(f"""const {{ earnedDeeds }} = await import(app + 'core/deeds.js');
console.log(JSON.stringify(earnedDeeds({json.dumps(lines)}).map((d) => d.id)));""")

    def test_a_critical_on_a_nineteen_is_no_twenty(self):
        self.assertEqual(self.earned(("attack", {"nat": 19, "crit": True}), ("crit", {"weapon": "Sword"}), ("roll", {"nat": 19, "crit": True})), [])
        self.assertEqual(self.earned(("attack", {"nat": 20, "crit": True})), ["natural_twenty"])

    def test_two_twenties_are_two_throws(self):
        one = [("attack", {"nat": 20}), ("roll", {"nat": 20})]              # one die, written down twice
        self.assertEqual(self.earned(*one), ["natural_twenty"])
        self.assertIn("twice_blessed", self.earned(*one, ("roll", {"nat": 20})))
        self.assertNotIn("twice_blessed", self.earned(*one, ("roll", {"nat": 3}), ("roll", {"nat": 20})))

    def test_a_hero_made_at_level_ten_has_not_got_there(self):
        self.assertEqual(self.earned(("journal", {"text": "Created Kim"}), ("level_up", {"level": 10})), [])
        self.assertEqual(self.earned(("roll", {"nat": 9}), ("level_up", {"level": 5})), ["a_new_chapter", "seasoned"])

    def test_only_a_page_that_came_right_back_has_the_time_between_count(self):
        def played(**more):
            lines = [line(0, "roll", nat=1), line(1, "play_marked", on=True), line(2, "roll", nat=2), line(3, "play_marked", on=False),
                     line(4, "roll", nat=3), line(5, "play_marked", on=True, **more), line(6, "roll", nat=4), line(7, "play_marked", on=False), line(8, "roll", nat=5)]
            return ask(f"""const {{ inPlay }} = await import(app + 'core/deeds.js');
console.log(JSON.stringify(inPlay({json.dumps(lines)}).filter((e) => e.type === 'roll').map((e) => e.payload.nat)));""")
        self.assertEqual((played(), played(again=True)), ([2, 4], [2, 3, 4]))

    def test_healed_back_up_means_down_and_healed(self):
        down, heal = ("downed", {"name": "Kim"}), ("healed", {"target": "Kim", "amount": 4})
        self.assertEqual(self.earned(down, heal), ["stood_back_up"])
        self.assertEqual(self.earned(down, ("rest_long", {}), heal), ["well_rested"])
        self.assertEqual(self.earned(down, ("death_save", {"roll": 20, "result": "revive"}), heal), ["natural_twenty", "back_from_the_brink"])
        self.assertEqual(self.earned(down, ("healed", {"target": "Ann", "amount": 4})), [])
        self.assertNotIn("nine_lives", self.earned(*[down, heal] * 8, heal))
        self.assertIn("nine_lives", self.earned(*[down, heal] * 9))

    def test_only_your_own_words_make_a_chronicler(self):
        auto = ["Created Kim", "Starting equipment: option A — kit", "Strength check: 17 (d20:14 +3)", "Dexterity save: 9 (d20:9)",
                "Stealth: 12 (d20:[4, 9]->9 +3)", "The death save is a success after all, with 11"]
        self.assertEqual(self.earned(*[("journal", {"text": t}) for t in auto * 2]), [])
        self.assertEqual(self.earned(*[("journal", {"text": f"We met the keeper: {n} coins"}) for n in range(10)]), ["chronicler"])

    def test_evenings_are_days_with_this_hero_at_them(self):
        def rolls(*days):
            lines = [line(n, "roll", day=d, nat=9) for n, d in enumerate(days)]
            return ask(f"""const {{ earnedDeeds }} = await import(app + 'core/deeds.js');
console.log(JSON.stringify(earnedDeeds({json.dumps(lines)}).map((d) => d.id)));""")
        self.assertEqual(rolls(1, 1, 1, 1, 1), [])
        self.assertEqual(rolls(1, 2, 3, 4, 5), ["regular"])

    def test_every_one_says_how_hard_it_is_and_each_step_has_some(self):
        got = ask("""const { DEEDS, TIERS, TIER_NAMES } = await import(app + 'core/deeds.js');
console.log(JSON.stringify({ tiers: TIERS, names: Object.keys(TIER_NAMES), deeds: DEEDS.map((d) => [d.id, d.tier]) }));""")
        self.assertEqual(got["tiers"], got["names"])
        self.assertEqual(len({i for i, _ in got["deeds"]}), len(got["deeds"]))
        self.assertEqual({t for _, t in got["deeds"]}, set(got["tiers"]))


class Sent(Screens):
    """One table: the DM's laptop and a player's phone."""

    def setUp(self):
        super().setUp()
        self.keep("characters", hero("kim", "Kim Ironhand"))
        self.host()
        self.ann = self.seat("Ann", claim="kim")

    def phone(self):
        page = self.open("sheet", token=self.ann)
        page.set_viewport_size({"width": 390, "height": 844})
        self.until(page, "() => Array.isArray(JSON.parse(localStorage.getItem('toonanvil.deeds') || '{}').kim)")
        return page

    def desk(self, run=True):
        page = self.open("dm-screen", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1366, "height": 850})
        page.click(f"[data-keep='scr:{'run' if run else 'setup'}']")
        if run:
            self.came(lambda: [e["payload"]["on"] for e in self.story("play_marked")][-1:], [True])
        return page

    def write(self, page, type_, payload):
        page.evaluate("async ([t, p]) => (await import('/core/events.js')).log(t, p)", [type_, payload])

    def test_it_waits_for_the_dm_and_then_stops_the_room(self):
        phone, desk = self.phone(), self.desk()
        self.write(phone, "death_save", {"roll": 20, "result": "revive"})
        wait = desk.locator("#deeds-desk")
        self.shows(desk, "2 deeds wait for your word", "#deeds-desk")
        self.assertIn("Kim Ironhand Back from the brink", " ".join(wait.inner_text().split()))
        phone.wait_for_timeout(1200)
        self.assertEqual(phone.locator(".moment-deed").count(), 0)
        desk.click("#deeds-desk button[aria-label='Send Back from the brink to Kim Ironhand']")
        card = phone.locator(".moment-deed")
        card.wait_for()
        said = " ".join(card.inner_text().split())
        for word in ("Back from the brink", "Hard", "Your first deed", "kept in your Story"):
            self.assertIn(word, said)
        self.assertNotIn("Natural twenty", said)
        self.assertNotRegex(said, r"\d")
        self.assertLessEqual(phone.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        phone.wait_for_timeout(800)
        phone.click("#modes [data-place='story']")                       # the tap opens the Story and clears the card
        phone.click("[data-door='deeds']")
        phone.wait_for_selector(".deeds li.is-hard .deed-badge:has-text('Hard')")
        self.assertEqual((card.count(), phone.locator(".deeds li").count()), (0, 1))
        desk.click("#deeds-desk button[aria-label='Do not give Kim Ironhand Natural twenty']")
        wait.wait_for(state="hidden")
        self.came(lambda: [e["payload"]["deed"] for e in self.story("deed_passed")], ["natural_twenty"])
        desk.reload()
        phone.reload()
        phone.click("[data-door='deeds']")
        phone.wait_for_selector(".deeds")
        phone.wait_for_timeout(2800)
        self.assertEqual((card.count(), wait.is_visible()), (0, False))   # said once, asked once
        self.assertEqual((phone.crashed, desk.crashed), ([], []))

    def test_only_what_happens_in_run_and_only_asked_in_run(self):
        phone, desk = self.phone(), self.desk(run=False)
        self.write(phone, "rest_long", {})
        desk.click("[data-keep='scr:run']")
        self.came(lambda: len(self.story("play_marked")), 1)
        self.write(phone, "spell_cast", {"level": 1})
        self.shows(desk, "A deed waits for your word", "#deeds-desk")
        self.shows(desk, "First spell", "#deeds-desk")
        self.assertNotIn("Well rested", desk.inner_text("#deeds-desk"))
        # On any of the DM's pages, folded away and back.
        desk.evaluate("location.hash = '#dm-world'")
        desk.wait_for_selector("[data-rendered='dm-world']")
        desk.click("[data-keep='deeds:fold']")
        self.assertEqual(desk.locator("#deeds-desk li").count(), 0)
        self.assertLessEqual(desk.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        desk.click("[data-keep='scr:setup']")
        desk.locator("#deeds-desk").wait_for(state="hidden")
        self.came(lambda: [e["payload"]["on"] for e in self.story("play_marked")], [True, False])

    def marks(self):
        return [e["payload"]["on"] for e in self.story("play_marked")]

    def test_a_dm_who_has_left_runs_nothing(self):
        phone, desk = self.phone(), self.desk()
        desk.goto("about:blank")                                         # as closing the tab does
        self.came(self.marks, [True, False])
        self.write(phone, "spell_cast", {"level": 1})
        desk = self.desk()                                               # back again, and Run is pressed
        self.write(phone, "rest_long", {})
        self.shows(desk, "A deed waits for your word", "#deeds-desk")
        self.shows(desk, "Well rested", "#deeds-desk")
        self.assertNotIn("First spell", desk.inner_text("#deeds-desk"))

    def test_a_page_that_closes_while_the_mark_is_written_still_says_so(self):
        desk = self.desk(run=False)
        # The first mark is under way, and has not landed, when the page closes.
        desk.evaluate("""async () => {
          const was = window.fetch; window.closes = false;
          window.fetch = async (url, opts) => {
            const mark = String(opts?.body || '').includes('play_marked') && String(opts.body).includes('"on":true');
            const got = await was(url, opts);
            if (mark && !window.closes) { window.closes = true; window.dispatchEvent(new PageTransitionEvent('pagehide')); }
            return got; }; }""")
        desk.click("[data-keep='scr:run']")
        self.came(lambda: self.marks()[:2], [True, False])

    def test_what_happens_while_the_dms_page_loads_anew_counts(self):
        phone, desk = self.phone(), self.desk()
        # Its script comes late, so the page is gone for as long as it takes to cast a spell.
        held, late = [], [True]
        desk.route("**/ui/deeds-desk.js", lambda r: held.append(r) if late[0] else r.continue_())
        desk.reload(wait_until="commit")
        self.came(self.marks, [True, False])
        self.write(phone, "spell_cast", {"level": 1})
        self.came(lambda: len(self.story("spell_cast")), 1)
        late[0] = False
        for r in held:
            r.continue_()
        self.came(self.marks, [True, False, True])
        self.shows(desk, "First spell", "#deeds-desk")

    def test_a_dm_who_comes_back_to_set_up_runs_nothing(self):
        """Their laptop went dark in the middle of the game, and no page could say goodbye."""
        self.post("/api/events", [{"id": "on", "ts": "2026-03-01T12:00:00Z", "type": "play_marked", "cat": "world", "v": 2, "payload": {"on": True}}], token=self.dm)
        self.open("dm-screen", role="dm", token=self.dm)
        self.came(self.marks, [True, False])

    def test_a_second_screen_of_the_dm_that_closes_leaves_the_game_running(self):
        phone, desk = self.phone(), self.desk()
        second = self.desk()
        desk.wait_for_timeout(2500)
        was = self.marks()
        second.goto("about:blank")
        self.came(self.marks, was + [False, True])
        desk.wait_for_timeout(2500)
        self.assertEqual(self.marks(), was + [False, True], "and the two do not go on contradicting each other")
        self.write(phone, "spell_cast", {"level": 1})
        self.shows(desk, "First spell", "#deeds-desk")

    def test_send_all_is_one_announcement(self):
        phone, desk = self.phone(), self.desk()
        for type_, payload in (("spell_cast", {"level": 1}), ("rest_long", {}), ("roll", {"nat": 20})):
            self.write(phone, type_, payload)
        self.shows(desk, "3 deeds wait for your word", "#deeds-desk")
        desk.click("#deeds-desk button:has-text('Send all three')")
        self.shows(phone, "Natural twenty", ".moment-deed")
        self.assertRegex(phone.inner_text(".moment-deed").lower(), "three deeds earned")
        self.assertEqual(len(self.story("deed_awarded")), 3)

    def test_a_player_gives_themselves_nothing(self):
        for kind in ("deed_awarded", "deed_passed", "play_marked"):
            got = self.post("/api/events", [{"type": kind, "characterId": "kim", "payload": {"deed": "slayer", "on": True}}], token=self.ann)
            self.assertEqual(got.status, 403, kind)
        self.desk()
        raw = self.get("/api/events?limit=0", token=self.ann).raw
        self.assertNotIn(b"play_marked", raw)
