"""What three reviewers proved about the joined checks (3.13), each held by a test.

On the desk: a roll written for a hero nobody plays is no answer to a check the
phones were asked for; a total with no DC beside it reads as words; the two
ticks stand on one line; "Call it" at 380 wide shows the fold's heading; a foe
that is Unconscious notices nothing; the focus stays with the keyboard.
On the phone: "Hidden" is not "from the DM", two heroes on one seat read with
one colon, and the focus stays. On the Deck: a job is held to the book.

The server's side of the same findings is in tests/test_check_call.py and
tests/test_v37_given.py, the sums in tests/test_help.py and tests/test_crafting.py.

Run: flock <browser lock> python3 -m unittest tests.test_checks_repair
"""
from __future__ import annotations

import json
import unittest

import tests.test_checks_desk as at
import tests.test_checks_phone_side as side
import tests.test_crafting as crafting
from tests.doors import check_page, hero_page, you
from tests.test_checks_desk import DC, FOLD, WHAT
from tests.test_checks_phones import ADA, KIM, TALLY, Asked
from tests.test_items import NODE, ask
from tests.test_link import hero

setUpModule, tearDownModule = at.setUpModule, at.tearDownModule

FOCUS = "() => { const a = document.activeElement; return [a.tagName, a.dataset.keep || '', (a.getAttribute('aria-label') || a.textContent || '').trim().slice(0, 60)]; }"
ONE_LINE = """() => [...document.querySelectorAll("[data-keep='party:check'] label.call-tick")].map((label) => {
  const words = [...label.childNodes].find((n) => n.nodeType === 3 && n.textContent.trim());
  const range = document.createRange(); range.selectNodeContents(words);
  const box = label.querySelector('input').getBoundingClientRect();
  return [label.textContent.trim(), range.getClientRects().length, Math.round(range.getBoundingClientRect().left - box.right) < 24]; })"""


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class TheWords(unittest.TestCase):
    def test_hidden_is_not_hidden_from_the_dm(self):
        """The Story says an effect "<name> from <giver>". A hero hides from foes, and the DM is who says so."""
        got = ask("""
const events = await import(app + 'core/events.js');
const { fromWords } = await import(app + 'core/given.js');
console.log(JSON.stringify([events.describe('effect_gained', { name: 'Hidden', from: 'the DM' }), events.describe('effect_gained', { name: 'Bless', from: 'Ann' }),
  events.describe('effect_gained', { name: 'Bless' }), fromWords({ key: 'own:hidden', name: 'Hidden', from: { name: 'the DM' } }),
  fromWords({ key: 'bless', name: 'Bless', from: { name: 'Ann' } }), fromWords({ name: 'Odd' })]));""")
        self.assertEqual(got, ["Hidden, as the DM says", "Bless from Ann", "Bless", "as the DM says", "from Ann", "from somebody"])


class OnTheDesk(Asked):
    def test_a_roll_for_a_hero_nobody_plays_is_no_answer(self):
        """Any seat may write a roll for a hero that nobody holds. Once the phones were asked, the desk counts
        the log's rolls only for a hero whose own player could have written them, and says where they are from."""
        desk = self.desk()
        mo = self.seat("Mo")
        self.ask(desk, dc="12")
        self.shows(desk, "nobody plays Ada Reed here: type the total", ADA)
        forged = {"type": "roll", "payload": {"kind": "skill", "label": "Stealth", "total": 30, "nat": 20, "faces": [20]}}
        self.assertEqual(self.post("/api/events", [{**forged, "id": "forged-1", "characterId": "ada"}], token=mo).status, 200)
        self.assertEqual(self.post("/api/events", [{**forged, "id": "forged-2", "characterId": "kim"}], token=mo).status, 403)
        # Kim's own phone is an older one: it rolls on the sheet, and that is counted, and said.
        own = {**forged, "id": "own-1", "characterId": "kim", "payload": {**forged["payload"], "total": 14}}
        self.assertEqual(self.post("/api/events", [own], token=self.kim).status, 200)
        self.shows(desk, "14 passed, rolled on their sheet", KIM)
        self.assertEqual(desk.inner_text(f"{ADA} .call-said"), "nobody plays Ada Reed here: type the total")
        self.assertEqual(desk.locator(f"{ADA} button:has-text('hidden')").count(), 0)
        self.shows(desk, "1 of 2 passed.", TALLY)
        self.assertEqual(self.story("check_answered"), [])
        self.assertEqual(desk.crashed, [])

    def test_a_total_with_no_dc_beside_it_reads_as_words(self):
        """ "13was 7, with Tactical Mind" and "19typed by you" were what the desk said with the DC field empty."""
        desk = self.desk()
        self.ask(desk, dc="")
        self.answer(self.kim, "kim", 7)
        self.answer(self.kim, "kim", 13, n=1, using="Tactical Mind")
        self.shows(desk, "13, was 7, with Tactical Mind", KIM)
        self.count(desk, "ada", 19)
        self.shows(desk, "19, typed by you", ADA)
        self.shows(desk, "With no DC only the totals are shown.", TALLY)
        desk.fill(DC, "12")
        self.shows(desk, "13 passed, was 7, with Tactical Mind", KIM)
        self.shows(desk, "19 passed, typed by you", ADA)
        self.assertEqual(desk.crashed, [])

    def test_the_two_ticks_stand_on_one_line_each(self):
        desk = self.desk()
        for width in (1280, 380):
            desk.set_viewport_size({"width": width, "height": 800})
            desk.wait_for_timeout(200)
            with self.subTest(width=width):
                self.assertEqual(desk.evaluate(ONE_LINE), [["Tell them the DC", 1, True], ["As a group", 1, True]])
        self.assertEqual(desk.crashed, [])

    def test_call_it_on_a_narrow_screen_shows_what_was_filled(self):
        """At 380 wide the fold landed with its heading and its first label under the bar that stays at the top."""
        desk = self.opened("dm-stage", self.dm, "dm")
        desk.set_viewport_size({"width": 380, "height": 800})
        desk.evaluate("() => { location.hash = 'dm-world'; }")
        desk.wait_for_selector("main [data-rendered='dm-world'] button:visible")
        desk.locator("main .world-bar button", has_text="Rules reference").first.click()
        desk.fill("[data-keep='reference']", "hide")
        desk.click(".rule-row summary:has(strong:text-is('Hide'))")
        self.press(desk, "Call it: Stealth, DC 15", ".rule-row[open]")
        self.assertEqual(self.stage(desk)[2:4], ["s:stealth", "15"])
        desk.wait_for_timeout(600)
        top, bar, tall = desk.evaluate(f"""() => [document.querySelector("{FOLD} > summary").getBoundingClientRect().top,
          document.querySelector('.chrome').getBoundingClientRect().bottom, innerHeight]""")
        self.assertGreaterEqual(top, bar - 1, "the fold's heading is under the bar")
        self.assertLess(top, tall - 44)
        self.assertEqual(desk.evaluate(FOCUS)[0], "SUMMARY")
        self.assertEqual(desk.crashed, [])


class WhoHides(at.Table):
    def count(self, desk, who, total):
        desk.fill(f"{FOLD} [data-keep='party:check:total:{who}']", str(total))
        desk.keyboard.press("Enter")
        self.shows(desk, f"{total} ", f"{FOLD} li[data-hero='{who}']")

    def test_a_foe_that_is_unconscious_notices_nothing(self):
        """SRD 5.2.1, Unconscious: "Unaware. You're unaware of your surroundings." """
        self.post("/api/table/close", {}, token=self.dm)
        desk = self.opened("dm-stage", None, "dm")
        desk.evaluate(at.SPY)
        desk.wait_for_selector("main [data-rendered='dm-deck'] button:visible")
        desk.evaluate("() => { location.hash = 'dm-stage'; }")
        desk.wait_for_selector("main [data-rendered='dm-stage'] .combatant")
        desk.click(f"{FOLD} > summary")
        desk.select_option(WHAT, "s:stealth")
        self.press(desk, "Watch for it", FOLD)
        self.count(desk, "kim", 20)
        self.press(desk, "They are hidden, with 20", f"{FOLD} li[data-hero='kim']")
        self.shows(desk, "Spy: passive Perception 16, does not notice.", at.HIDDEN)
        desk.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          r.toggleCondition(r.state.combatants.find((c) => c.name.startsWith('Spy')).id, 'Unconscious'); }""")
        self.count(desk, "ada", 3)                               # any redraw of the desk
        self.shows(desk, "Spy: unconscious, notices nothing.", at.HIDDEN)
        self.assertNotIn("passive Perception", desk.inner_text(at.HIDDEN))
        self.assertEqual(desk.locator(f"{at.HIDDEN} button:text-is('Roll Perception')").count(), 0)
        self.assertEqual(desk.crashed, [])

    def test_the_focus_stays_with_the_keyboard_when_a_hero_hides_and_is_found(self):
        self.post("/api/table/close", {}, token=self.dm)
        desk = self.opened("dm-stage", None, "dm")
        desk.click(f"{FOLD} > summary")
        desk.select_option(WHAT, "s:stealth")
        self.press(desk, "Watch for it", FOLD)
        self.count(desk, "kim", 18)
        desk.focus(f"{FOLD} li[data-hero='kim'] button:text-is('They are hidden, with 18')")
        desk.keyboard.press("Enter")
        self.shows(desk, "Kim Ironhand, DC 18 to find", at.HIDDEN)
        self.shows(desk, "hidden, DC 18 to find", f"{FOLD} li[data-hero='kim']")
        desk.wait_for_timeout(500)
        where = desk.evaluate(FOCUS)
        self.assertNotEqual(where[0], "BODY", "the focus fell to the page")
        self.assertTrue(desk.evaluate(f"() => document.querySelector(\"{FOLD}\").contains(document.activeElement)"), where)
        desk.focus(f"{at.HIDDEN} button:text-is('Kim Ironhand is found')")
        desk.keyboard.press("Enter")
        self.until(desk, "() => !document.querySelector('[data-hidden]')")
        desk.wait_for_timeout(500)
        where = desk.evaluate(FOCUS)
        self.assertNotEqual(where[0], "BODY", "the focus fell to the page")
        self.assertEqual(desk.crashed, [])


class OnThePhone(side.Phone):
    HIDE = {"name": "Hidden", "amount": 18, "rules": [{"type": "condition", "condition": "Invisible"}],
            "says": "It takes a DC 18 Wisdom (Perception) check to find you."}

    def test_hidden_is_not_said_to_be_from_the_dm(self):
        page = self.table(side.Hiding.ROGUE)
        out = self.post("/api/give", {"act": "act-hide-0001", "do": "give", "to": [{"hero": "kim"}], "time": {}, "own": self.HIDE}, token=self.dm)
        self.assertEqual(out.status, 200, out.body)
        self.told(page, "Hidden, as the DM says")
        you(page)
        self.shows(page, "It takes a DC 18 Wisdom (Perception) check to find you.", ".effects")
        self.assertEqual([s for s in page.evaluate("() => window.said") if "Hidden from" in s], [])
        box = page.inner_text(".effects")
        self.assertNotIn("from the DM", box)
        self.assertIn("as the DM says", box)
        self.assertEqual(page.crashed, [])

    def test_two_heroes_on_one_seat_read_with_one_colon(self):
        """ "Ada Reed: Thieves' Tools: 12, failed." """
        self.keep("characters", {**hero("ada", "Ada Reed"), **side.BOTH})
        page = self.table()
        self.assertEqual(self.post("/api/table/claim", {"characterId": "ada"}, token=self.kim).status, 200)
        for who in ("kim", "ada"):
            self.call(hid=who, said=True, dc=15, tool="Thieves' Tools", skill=None)
        self.until(page, f"() => document.querySelectorAll({json.dumps(side.ASK)}).length === 2")
        typed = {"id": "ans-dm-1", "type": "check_answered", "characterId": "ada",
                 "payload": {"call": side.CALL, "throw": None, "n": 0, "total": 12, "nat": None, "by": "dm", "with": None}}
        self.assertEqual(self.post("/api/events", [typed], token=self.dm).status, 200)
        self.shows(page, "Ada Reed, Thieves' Tools: 12, failed.", side.SAID)
        self.assertNotIn("Ada Reed:", page.inner_text(side.SAID))
        self.assertEqual(page.crashed, [])

    def test_the_focus_stays_with_the_keyboard_when_the_dice_are_rolled(self):
        page = self.table()
        self.call(said=True, dc=15)
        self.shows(page, "The DM asks", side.ASK)
        self.fall(page, 12)
        page.focus(f"{side.ASK} button:has-text('Roll it')")
        page.keyboard.press("Enter")
        self.shows(page, "Stealth: 17, made it.", side.SAID)
        page.wait_for_timeout(500)
        where = page.evaluate(FOCUS)
        self.assertNotEqual(where[0], "BODY", "the focus fell to the page")
        self.assertTrue(page.evaluate(f"() => document.activeElement.matches({json.dumps(side.SAID)})"), where)
        self.assertEqual(page.crashed, [])


class OnTheDeck(crafting.Making):
    FORGED = {"id": "mk-forged", "tool": "Smith's Tools", "name": "Plate Armor", "paidCp": 0, "days": 1, "workers": 1, "done": 1, "since": 1,
              "campaignId": "c", "item": {"id": "it-forged", "name": "Plate Armor", "kind": "armor", "qty": 1, "costCp": 150000, "ac": 25}}
    WIZARD = {"classes": [{"class": "wizard", "subclass": None, "level": 1}]}
    NOT_BEGUN = "[data-unbooked='kim']"

    def pack(self):
        return self.kim().get("inventory") or []

    def test_a_job_that_is_not_the_books_is_not_landed_by_the_deck(self):
        """Kim's player saved a finished job that paid nothing, for a tool she is not proficient with.
        The day turned, and the Deck put Plate Armor with AC 25 in her pack and told the Story the work was done."""
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 0}, "inventory": [], **self.WIZARD, "making": self.FORGED})
        desk = self.open("dm-deck", role="dm")
        self.shows(desk, "Being made: Kim Ironhand, a Plate Armor, 1 of 1 day")
        self.shows(desk, "Kim Ironhand's Plate Armor was not begun on the sheet as the book has it: they are not proficient with Smith's Tools.", self.NOT_BEGUN)
        self.press(desk, "Advance the day")
        self.came(lambda: self.disk("campaigns", "c")["day"], 13)
        desk.wait_for_timeout(900)
        self.assertEqual((self.pack(), self.story("making_done")), ([], []))
        self.assertEqual(self.kim()["making"]["id"], "mk-forged")
        self.assertEqual([s for s in desk.evaluate("() => window.said") if "finished" in s], [])
        self.shows(desk, "It is not put in their pack by itself.", self.NOT_BEGUN)
        # The DM may let it stand, and then it is the book's Plate Armor and not what a browser wrote.
        self.press(desk, "Put it in their pack", self.NOT_BEGUN)
        self.came(lambda: self.kim().get("making"), None)
        (plate,) = self.pack()
        self.assertEqual((plate["id"], plate["name"], plate["ac"], plate["qty"]), ("it-forged", "Plate Armor", "18", 1))       # the price list's own AC, as it writes it
        self.told(desk, "Kim Ironhand has finished a Plate Armor. It is in their pack.")
        self.came(lambda: [e["payload"]["name"] for e in self.story("making_done")], ["Plate Armor"])
        desk.wait_for_function("() => !document.querySelector('[data-unbooked]')")
        self.assertEqual(desk.crashed, [])

    def test_the_dm_drops_a_job_that_was_never_begun(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 0}, "inventory": [], **crafting.SMITH,
                                 "making": {**self.FORGED, "done": 0, "since": 12}})
        desk = self.open("dm-deck", role="dm")
        self.shows(desk, "Kim Ironhand's Plate Armor was not begun on the sheet as the book has it: it paid 0 CP where the materials cost 75 PP.", self.NOT_BEGUN)
        self.assertEqual(desk.locator(f"{self.NOT_BEGUN} button").all_inner_texts(), ["Drop it"])
        self.press(desk, "Drop it", self.NOT_BEGUN)
        self.came(lambda: self.kim().get("making"), None)
        desk.wait_for_function("() => !document.querySelector('[data-unbooked]')")
        self.assertEqual((self.pack(), self.story("making_done")), ([], []))
        self.assertEqual(desk.crashed, [])

    def test_a_job_of_the_book_lands_as_the_books_row(self):
        """The job is right, and its `item` holds numbers no Longsword has. What lands is the Longsword of the price list."""
        odd = {**crafting.JOB, "item": {**crafting.JOB["item"], "damage": "9d12", "ac": 25, "effects": [{"type": "ac_bonus", "value": 5}]}}
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 0}, "inventory": [], **crafting.SMITH, "making": odd})
        desk = self.open("dm-deck", role="dm")
        self.shows(desk, "Being made: Kim Ironhand, a Longsword, 2 of 2 days")
        self.assertEqual(desk.locator("[data-unbooked]").count(), 0)
        self.press(desk, "Advance the day")
        self.came(lambda: self.kim().get("making"), None)
        (sword,) = self.pack()
        self.assertEqual((sword["id"], sword["name"], sword["damage"], sword.get("ac"), sword.get("effects")), ("it-made", "Longsword", "1d8 Slashing", None, None))
        self.told(desk, "Kim Ironhand has finished a Longsword. It is in their pack.")
        self.assertEqual(desk.crashed, [])


class OnTheSheet(crafting.Making):
    def test_the_focus_stays_when_a_job_is_put_aside_and_taken_up(self):
        page = self.sheet(crafting.SMITH, making={**crafting.JOB, "since": 12}, currency={"gp": 23, "sp": 5})
        hero_page(page, "checks")
        check_page(page, "Tools")
        self.shows(page, "Making a Longsword, 0 of 2 days", crafting.MAKING)
        page.focus(f"{crafting.MAKING} button:text-is('Put it aside')")
        page.keyboard.press("Enter")
        self.came(lambda: self.kim()["making"]["since"], None)
        self.shows(page, "Go on with it", crafting.MAKING)
        page.wait_for_timeout(400)
        self.assertEqual(page.evaluate(FOCUS)[2], "Go on with it")
        page.keyboard.press("Enter")
        self.came(lambda: self.kim()["making"]["since"], 12)
        self.shows(page, "Put it aside", crafting.MAKING)
        page.wait_for_timeout(400)
        self.assertEqual(page.evaluate(FOCUS)[2], "Put it aside")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
