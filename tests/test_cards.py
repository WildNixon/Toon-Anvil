"""What comes to a player comes as one card, on whatever screen they are."""
from __future__ import annotations

import json
import unittest

from tests.test_evening import FIGHT
import tests.test_handouts as handouts
import tests.test_link as link
import tests.test_words as words

setUpModule, tearDownModule = handouts.setUpModule, handouts.tearDownModule

CARD = ".card-up"
CALL = {"id": "call-1", "ability": "dex", "dc": 13, "targets": ["p0"], "answers": {}, "label": "Dexterity save"}

# How far the letters stand off from what is behind them: 4.5 is what can be read.
CONTRAST = """(b) => {
  const c = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const behind = []; for (let n = b; n; n = n.parentElement) behind.unshift(getComputedStyle(n).backgroundColor);
  const lit = (colours) => { c.fillStyle = '#fff'; for (const x of colours) { c.fillRect(0, 0, 1, 1); c.fillStyle = x; } c.fillRect(0, 0, 1, 1);
    const [r, g, bl] = [...c.getImageData(0, 0, 1, 1).data].map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl; };
  const [a, z] = [lit(behind), lit([...behind, getComputedStyle(b).color])].sort((x, y) => y - x);
  return (a + 0.05) / (z + 0.05); }"""


class AtTheTable(handouts.Screens):
    def setUp(self):
        super().setUp()
        self.keep("characters", words.hero("bo", "Bo Reed"))
        self.host()
        self.kim, self.bo = self.seat("Kim", "kim"), self.seat("Bo", "bo")


class Rules(AtTheTable):
    def test_which_one_is_up(self):
        page = self.open("table", token=self.kim)
        got = page.evaluate("""async () => {
          const c = await import('/core/cards.js');
          const of = (...k) => k.reduce((all, [id, kind]) => c.put(all, { id, kind, title: id }), []);
          const say = (cards, how) => { const s = c.stack(cards, how); return [s.up?.id || null, s.waiting]; };
          const two = of(['t', 'trade'], ['s', 'save']);
          const words = c.stack(of(['a', 'word'], ['b', 'word'], ['t', 'trade']));
          return { urgent: say(two), turn: say(of(['t', 'trade']), { myTurn: true }), turnSave: say(two, { myTurn: true }),
            asked: say(of(['t', 'trade']), { myTurn: true, asked: true }), later: say(c.later(two, 's')), all: say(c.later(of(['t', 'trade']), 't')), fight: say(of(['t', 'trade'], ['f', 'fight'], ['s', 'save'])), fightOnly: say(of(['t', 'trade'], ['f', 'fight'])),
            one: [words.up.title, words.up.ids, words.waiting], same: c.put(two, { id: 't', kind: 'trade', title: 'new' }).length, none: say([]),
            behind: say(c.later(of(['t', 'trade'], ['u', 'turn']), 'u'), { myTurn: true, asked: true }) };
        }""")
        self.assertEqual(got, {"urgent": ["s", 1], "turn": [None, 1], "turnSave": ["s", 1], "asked": ["t", 0], "later": ["t", 1],
                               "all": [None, 1], "fight": ["s", 2], "fightOnly": ["f", 1], "one": ["2 words for you", ["a", "b"], 1], "same": 2, "none": [None, 0], "behind": ["t", 1]})


class OnThePhone(AtTheTable):
    def fight(self, **more):
        self.keep("encounters", {**FIGHT, "combatants": [
            {"id": "p0", "name": "Kim Ironhand", "side": "ally", "kind": "pc", "characterId": "kim", "ac": 15, "hp": 28, "hpMax": 28, "init": 18, "conditions": []},
            {"id": "p1", "name": "Bo Reed", "side": "ally", "kind": "pc", "characterId": "bo", "ac": 15, "hp": 28, "hpMax": 28, "init": 12, "conditions": []}], "turn": 1, **more})
        # Only a save over the wire is told to a phone that is open.
        res = self.request("PUT", "/api/encounters/current", {**self.disk("encounters", "current"), "name": "Now"}, token=self.dm)
        self.assertEqual(res.status, 200, res.body)

    def test_a_word_goes_to_one_phone_and_is_answered(self):
        kim, bo = self.open("pack", token=self.kim), self.open("table", token=self.bo)
        self.press(kim, "Later", CARD) if kim.locator(CARD).count() else None
        bo.click("[data-door='notes']")
        bo.click("[data-words] button:has-text('Write a word')")
        bo.get_by_label("To", exact=True).select_option(label="Kim Ironhand")
        bo.get_by_label("What you say").fill("Watch the baker")
        bo.click("button:text-is('Send it')")
        self.shows(kim, "Watch the baker", CARD)
        self.press(kim, "Answer", CARD)
        self.assertEqual(kim.get_by_label("To", exact=True).evaluate("n => n.selectedOptions[0].textContent"), "Bo Reed")
        kim.get_by_label("What you say").fill("I will")
        kim.click("button:text-is('Send it')")
        self.shows(bo, "I will", CARD)
        self.shows(bo, "I will", ".words-list")
        self.assertEqual(bo.locator(CARD).inner_text().count("Watch the baker"), 0)

    def test_a_talk_put_off_stays_put_off_while_it_goes_on(self):
        scene = {"id": "scn-abc", "campaignId": None, "title": "The mill at dusk", "state": "live", "cast": [], "people": {}, "turns": [], "interest": 2, "patience": 3}
        self.keep("scenes", scene)
        kim = self.open("pack", token=self.kim)
        self.shows(kim, "A talk: The mill at dusk", CARD)
        kim.evaluate("""async () => { const c = await import('/ui/cards.js'); window.up = 0;
          new MutationObserver(() => { if (document.querySelector('.card-up[data-kind=talk]')) window.up += 1; }).observe(document.body, { childList: true, subtree: true }); }""")
        self.press(kim, "Later", CARD)
        self.until(kim, "() => !document.querySelector('.card-up[data-kind=talk]')")
        kim.evaluate("() => { window.up = 0; }")
        for turn in (3, 4):
            res = self.request("PUT", "/api/scenes/scn-abc", {**self.disk("scenes", "scn-abc"), "interest": turn}, token=self.dm)
            self.assertEqual(res.status, 200, res.body)
            kim.wait_for_timeout(900)
        self.assertEqual(kim.evaluate("window.up"), 0)
        res = self.request("PUT", "/api/scenes/scn-abc", {**self.disk("scenes", "scn-abc"), "state": "over"}, token=self.dm)
        self.assertEqual(res.status, 200, res.body)
        self.until(kim, "() => !document.querySelector('.card-up')")

    def test_a_save_comes_up_on_the_pack_and_not_twice_on_now(self):
        kim = self.open("pack", token=self.kim)
        self.fight(call=CALL)
        kim.wait_for_selector(f"{CARD} .save-ask")
        kim.click("#modes [data-place='now']")
        kim.wait_for_selector("main .save-ask")
        self.until(kim, "() => !document.querySelector('.card-up .save-ask')")
        self.assertEqual(kim.locator(".save-ask").count(), 1)

    def test_nor_when_the_screen_is_slow_to_draw(self):
        """The card looked once, a quarter of a second after the screen opened. On a slow phone the save then stood there twice."""
        kim = self.open("pack", token=self.kim)
        self.knows_of_no_fight(kim)
        self.fight(call=CALL)
        kim.wait_for_selector("main .save-ask")         # the room of the fight opened by itself
        kim.wait_for_timeout(600)                       # what the card looks for by itself is over
        kim.evaluate("() => { window.late = document.querySelector('main .save-ask'); window.at = window.late.parentNode; window.late.remove(); }")
        self.until(kim, "() => Boolean(document.querySelector('.card-up .save-ask'))", timeout=4)
        kim.evaluate("() => window.at.append(window.late)")
        self.until(kim, "() => !document.querySelector('.card-up .save-ask')", timeout=4)

    def test_a_total_half_typed_stays_when_another_answers(self):
        self.fight()
        kim = self.open("sheet", token=self.kim)
        kim.wait_for_selector("#modes [data-place='now']:has-text('Fight')")
        kim.click("#modes [data-place='pack']")
        self.fight(call={**CALL, "targets": ["p0", "p1"]})
        box = kim.locator(f"{CARD} input")
        box.fill("14")
        kim.evaluate("() => { document.querySelector('.card-up').dataset.old = '1'; }")
        self.fight(call={**CALL, "targets": ["p0", "p1"], "answers": {"p1": {"total": 9, "nat": 8, "by": "player", "pass": False}}})
        kim.wait_for_selector(".card-up:not([data-old])")
        self.assertEqual(box.input_value(), "14")
        kim.click(f"{CARD} button:text-is('Send')")
        log = self.sandbox.data / "events.jsonl"               # not there until the first line is
        self.came(lambda: [json.loads(x)["payload"]["total"] for x in (log.read_text(encoding="utf-8") if log.exists() else "").splitlines()
                           if '"save_rolled"' in x], [14])

    def under_the_finger(self, page, button, redraw):
        """Down on the button, the screen drawn again in between, and up."""
        page.locator(button).wait_for()
        page.wait_for_timeout(700)                      # what draws by itself is over
        at = link.place(page, button)
        page.mouse.move(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        page.locator(button).evaluate("(n) => { window.old = n; }")
        page.mouse.down()
        page.evaluate(redraw)
        self.until(page, "() => !window.old.isConnected")
        page.mouse.up()

    def saves(self):
        log = self.sandbox.data / "events.jsonl"
        return (log.read_text(encoding="utf-8") if log.exists() else "").count('"save_rolled"')

    def test_a_tap_on_a_card_counts_when_it_is_redrawn_under_the_finger(self):
        self.fight()
        kim = self.open("sheet", token=self.kim)
        kim.wait_for_selector("#modes [data-place='now']:has-text('Fight')")
        kim.click("#modes [data-place='pack']")
        self.fight(call=CALL)
        self.under_the_finger(kim, f"{CARD} .save-ask button:text-matches('^Roll it')",
                              "async () => (await import('/ui/cards.js')).paint()")
        self.came(self.saves, 1)
        kim.wait_for_timeout(600)
        self.assertEqual(self.saves(), 1, "once")

    def test_a_tap_goes_to_the_same_button_only_and_once(self):
        kim = self.open("settings", token=self.kim)
        kim.evaluate("""() => {
          window.taps = [];
          window.put = (words, mark, press = '', own = 'Cast', then = null) => {
            document.querySelector('#tapbox')?.remove();
            const box = document.createElement('div');
            box.id = 'tapbox';
            box.style.cssText = 'position:fixed;inset:80px auto auto 20px;z-index:99999;background:#fff';
            const b = document.createElement('button');
            b.textContent = own;
            if (press) b.dataset.press = press;
            b.style.cssText = 'display:block;width:120px;height:50px';
            b.onclick = () => { window.taps.push(mark); if (then) window.put(words, then, press, own); };
            box.append(b, words);
            document.body.append(box);
          };
        }""")

        def tap(before, after=None):
            kim.evaluate("(w) => { window.taps = []; window.put(w, 'old'); }", before)
            at = kim.locator("#tapbox button").bounding_box()
            kim.mouse.move(at["x"] + 20, at["y"] + 20)
            kim.mouse.down()
            if after:
                kim.evaluate("(w) => window.put(w, 'new')", after)
            kim.mouse.up()
            kim.wait_for_timeout(500)
            return kim.evaluate("() => window.taps")

        self.assertEqual(tap("Bless"), ["old"])
        self.assertEqual(tap("Bless", "Bless"), ["new"])
        self.assertEqual(tap("Bless", "Bane"), [], "another spell stands there now")
        # It says in full what it does: then the numbers beside it may change. Another turn is another thing.
        for press, own, want in (("f1:t2:next", "Cast", ["new"]), ("f1:t3:next", "Cast", []), ("f1:t2:next", "Dodge", [])):
            kim.evaluate("() => { window.put('12 of 20', 'old', 'f1:t2:next'); window.taps = []; }")
            at = kim.locator("#tapbox button").bounding_box()
            kim.mouse.move(at["x"] + 20, at["y"] + 20)
            kim.mouse.down()
            kim.evaluate("([press, own]) => window.put('9 of 20', 'new', press, own)", [press, own])
            kim.mouse.up()
            kim.wait_for_timeout(300)
            self.assertEqual(kim.evaluate("() => window.taps"), want, (press, own))
        kim.evaluate("() => { window.put('Bless', 'old'); window.taps = []; }")
        kim.mouse.move(at["x"] + 20, at["y"] + 20)
        kim.mouse.down()
        kim.evaluate("() => window.put('Bless', 'new')")
        kim.mouse.move(at["x"] + 20, at["y"] + 300)
        kim.mouse.up()
        kim.wait_for_timeout(300)
        self.assertEqual(kim.evaluate("() => window.taps"), [], "the finger slid away")
        kim.evaluate("() => { window.put('Bless', 'old'); window.taps = []; }")
        kim.locator("#tapbox button").dblclick()
        self.assertEqual(kim.evaluate("() => window.taps"), ["old", "old"])
        # A real finger: the browser may bring its own click a moment after.
        touch = kim.context.new_cdp_session(kim)
        touch.send("Emulation.setTouchEmulationEnabled", {"enabled": True})
        for after, want in ((None, ["old"]), ("Bless", ["new"]), ("Bane", 1), ("again", ["new"])):
            kim.evaluate("() => { window.put('Bless', 'old'); window.taps = []; }")
            at = kim.locator("#tapbox button").bounding_box()
            touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": at["x"] + 20, "y": at["y"] + 20}]})
            if after:
                # "again": what it does draws the screen once more, with the next thing in the same place.
                kim.evaluate("(w) => window.put(w === 'again' ? 'Bless' : w, 'new', '', 'Cast', w === 'again' ? 'third' : null)", after)
            touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            kim.wait_for_timeout(600)
            taps = kim.evaluate("() => window.taps")
            if want == 1:
                self.assertLessEqual(len(taps), 1, "what the browser does by itself, and no more")
            else:
                self.assertEqual(taps, want)

    def test_a_tap_on_the_bar_counts_when_it_is_redrawn_under_the_finger(self):
        kim = self.open("pack", token=self.kim)
        at = kim.locator(".rb-hp").bounding_box()
        kim.mouse.move(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        kim.mouse.down()
        kim.evaluate("async () => (await import('/ui/ribbon.js')).refresh()")      # as a hit from the DM does
        kim.mouse.up()
        kim.locator("#hp-amount").wait_for(timeout=3000)
        # What was held back is drawn, and a finger that never lifts holds nothing for long.
        kim.evaluate("() => { document.querySelector('.rb-hp').dataset.old = '1'; }")
        kim.mouse.down()
        kim.evaluate("async () => (await import('/ui/ribbon.js')).refresh()")
        kim.wait_for_selector(".rb-hp:not([data-old])", timeout=3000)

    def test_a_heal_counts_on_a_phone_that_has_not_heard_of_the_hit(self):
        """It shows a hero at full, so there the heal changes nothing. The hero is not at full."""
        kim = self.open("pack", token=self.kim)
        full = self.disk("characters", "kim")
        kim.route("**/api/characters**", lambda r: r.abort() if r.request.method == "GET" else r.continue_())
        hit = {**full, "hp": {**full["hp"], "current": full["hp"]["max"] - 6}}
        self.assertEqual(self.put("/api/characters/kim?changed=hp", hit, token=self.dm).status, 200)
        kim.wait_for_timeout(400)
        self.assertIn(f'{full["hp"]["max"]}/{full["hp"]["max"]}', kim.inner_text(".rb-hp"), "it has not heard")
        kim.click(".rb-hp")
        kim.fill("#hp-amount", "4")
        kim.click("#rb-hp button:text-is('Heal')")
        self.came(lambda: self.disk("characters", "kim")["hp"]["current"], full["hp"]["max"] - 2)
        self.shows(kim, f'{full["hp"]["max"] - 2}/{full["hp"]["max"]}', ".rb-hp")

    def test_and_when_the_first_try_is_lost_on_the_way(self):
        kim = self.open("pack", token=self.kim)
        full, lost = self.disk("characters", "kim"), []

        def way(route):
            if route.request.method == "PUT" and not lost:
                lost.append(route.request.post_data_json["hp"])
                hit = {**full, "hp": {**full["hp"], "current": full["hp"]["max"] - 6}}
                self.assertEqual(self.put("/api/characters/kim?changed=hp", hit, token=self.dm).status, 200)
                return route.abort()
            return route.continue_()
        kim.route("**/api/characters/**", way)
        kim.click(".rb-hp")
        kim.fill("#hp-amount", "4")
        kim.click("#rb-hp button:text-is('Heal')")
        self.came(lambda: self.disk("characters", "kim")["hp"]["current"], full["hp"]["max"] - 2)
        self.assertEqual([h["current"] for h in lost], [full["hp"]["max"]])

    def test_heal_and_temp_can_be_read_on_the_bar(self):
        kim = self.open("pack", token=self.kim)
        for width in (360, 1280):
            kim.set_viewport_size({"width": width, "height": 740})
            if not kim.locator("#rb-hp").is_visible():
                kim.click(".rb-hp")
            for name in ("Heal", "Temp"):
                with self.subTest(name, width=width):
                    button = kim.locator(f"#rb-hp button:text-is('{name}')")
                    for over in (False, True):
                        button.hover() if over else kim.mouse.move(2, 700)
                        kim.wait_for_timeout(250)                 # the colour fades in
                        self.assertGreaterEqual(button.evaluate(CONTRAST), 4.5, over)

    def test_a_trade_waits_until_the_turn_is_over(self):
        self.fight(turn=0)
        kim = self.open("now", token=self.kim)                   # they saw that it is their turn: elsewhere a card would say so first
        kim.wait_for_selector("main .your-turn")
        kim.wait_for_selector("#modes [data-place='now']:has-text('Fight')")
        kim.click("#modes [data-place='pack']")
        kim.wait_for_function("async () => Boolean((await import('/ui/cards-live.js')))")
        kim.wait_for_timeout(600)
        kim.evaluate("async () => (await import('/ui/cards.js')).offer({ id: 'x', kind: 'trade', title: 'A trade' })")
        self.shows(kim, "1 waiting", CARD)
        self.assertEqual(kim.locator(CARD).get_by_text("A trade").count(), 0)
        kim.click(f"{CARD} .card-more")
        self.shows(kim, "A trade", CARD)

    def test_a_level_the_dm_grants(self):
        kim = self.open("pack", token=self.kim)
        self.post("/api/table/grant", {"characterId": "kim", "level": 4}, token=self.dm)
        self.shows(kim, "can reach level 4", CARD)
        self.press(kim, "Level up now", CARD)
        self.until(kim, "() => location.hash.startsWith('#build')")


if __name__ == "__main__":
    unittest.main()
