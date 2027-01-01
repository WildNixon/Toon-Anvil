"""A check the DM asks for, on the player's phone.

The DM's lines are written by hand here, as the desk writes them (callLines in
app/core/checks.js): the desk is another hand's work. What the phone shows, what
it sends, and what it never holds.

Run: flock <browser lock> python3 -m unittest tests.test_checks_phone_side
"""
from __future__ import annotations

import json
import re
import unittest

import tests.test_words as words
from tests._harness import without_chance
from tests.doors import you
from tests.test_checks_sheet import CARDS, FALL
from tests.test_link import hero
from tests.test_v37_fix_screens import DIE
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

CALL, NEXT = "chk-000000000001", "chk-000000000002"
ASK = ".save-ask"
SAID = ".save-said"
TOTAL = f"{ASK} input[data-keep^='check-total:']"
# Thieves' Tools from the rogue in her, and Tactical Mind from the fighter. Stealth is +5.
BOTH = {"classes": [{"class": "rogue", "subclass": None, "level": 1}, {"class": "fighter", "subclass": None, "level": 2}],
        "abilities": {"str": 14, "dex": 16, "con": 12, "int": 12, "wis": 10, "cha": 10},
        "skills": ["stealth", "sleight of hand"]}
HIDDEN = {"id": "h", "key": "own:hidden", "name": "Hidden", "amount": 18, "from": {"name": "the DM", "dm": True}, "time": {},
          "says": "It takes a DC 18 Wisdom (Perception) check to find you.", "rules": [{"type": "condition", "condition": "Invisible"}]}


class Phone(Screens):
    def table(self, who=None, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), **(who or BOTH), **more})
        self.host()
        self.kim = self.seat("Kim", "kim")
        return self.open("now", token=self.kim)

    def call(self, call=CALL, hid="kim", **said):
        payload = {"call": call, "skill": "stealth", "tool": None, "ability": "", "save": None,
                   "said": False, "dc": None, "group": False, **said}
        out = self.post("/api/events", [{"id": f"{call}.{hid}", "type": "check_called", "characterId": hid, "payload": payload}], token=self.dm)
        self.assertEqual(out.status, 200, out.body)

    def close(self, call=CALL, hid="kim"):
        out = self.post("/api/events", [{"id": f"{call}.{hid}.end", "type": "check_closed", "characterId": hid, "payload": {"call": call}}], token=self.dm)
        self.assertEqual(out.status, 200, out.body)

    def answers(self):
        return [(e["payload"]["total"], e["payload"]["n"], e["payload"]["by"], e["payload"]["with"]) for e in self.story("check_answered")]

    def fall(self, page, *faces):
        page.evaluate("() => document.querySelector('#rollcards')?.replaceChildren()")
        page.evaluate(FALL, list(faces))

    def roll(self, page):
        page.locator(f"{ASK} button", has_text="Roll it").click()


class Asked(Phone):
    def test_a_dc_that_is_said_shows_the_chance_and_how_it_went(self):
        page = self.table()
        self.call(said=True, dc=15, group=True)
        self.shows(page, "The DM asks", ASK)
        card = page.inner_text(ASK)
        self.assertIn("Stealth, DC 15", card)
        # +5 against 15: a 10 or more on the die, 11 faces of 20.
        self.assertIn("55%", card)
        self.assertIn("At least half of you must make it.", card)
        self.assertNotIn("SRD", card)
        self.assertIn("Roll it +5", page.inner_text(f"{ASK} button >> nth=0"))
        self.fall(page, 12)
        self.roll(page)
        self.shows(page, "Stealth: 17, made it.", SAID)
        self.came(self.answers, [(17, 0, "player", None)])
        self.assertEqual(page.locator(ASK).count(), 0)
        # The table's dice see the roll, as every roll: its total, and no DC.
        (rolled,) = self.story("roll")
        self.assertEqual((rolled["payload"]["label"], rolled["payload"]["total"]), ("Stealth", 17))
        self.assertNotIn("15", without_chance(json.dumps(rolled["payload"])))
        self.shows(page, "Passed against DC 15", CARDS)
        # The line goes when the DM closes the check.
        self.close()
        self.until(page, f"() => !document.querySelector({json.dumps(SAID)})")
        self.assertEqual(page.crashed, [])

    def test_a_dc_that_is_kept_shows_no_dc_no_chance_and_no_word_of_one(self):
        page = self.table()
        self.call()
        self.shows(page, "The DM asks", ASK)
        card = page.inner_text(ASK)
        self.assertIn("Stealth", card)
        for word in ("DC", "%", "kept", "secret", "hidden"):
            self.assertNotIn(word, card)
        self.fall(page, 4)
        self.roll(page)
        self.shows(page, "Stealth: 9, the DM has it.", SAID)
        self.assertNotRegex(page.inner_text("#rollcards"), r"Passed|Failed|DC")
        self.assertEqual(page.crashed, [])

    def test_a_typed_total_goes_to_the_dm_alone_and_outlives_a_redraw(self):
        page = self.table()
        self.call(said=True, dc=15)
        self.shows(page, "Rolled real dice?", ASK)
        self.assertEqual(page.get_attribute(TOTAL, "type"), "text")
        page.locator(TOTAL).press_sequentially("1")
        # Another hero's news redraws the rail: what is half typed stays.
        self.keep("characters", {**self.disk("characters", "kim"), "inspiration": True})
        self.post("/api/table/giving", {"open": True}, token=self.dm)
        self.heard_all(page)
        page.evaluate("async () => (await import('/core/live.js')).wake?.('table')")
        page.wait_for_timeout(300)
        self.assertEqual(page.input_value(TOTAL), "1")
        page.locator(TOTAL).press_sequentially("3")
        page.locator(TOTAL).press("Enter")
        self.shows(page, "Stealth: 13, failed.", SAID)
        self.came(self.answers, [(13, 0, "hand", None)])
        self.assertEqual(self.story("roll"), [])
        self.assertEqual(page.locator(CARDS).count(), 0)
        self.assertEqual(page.crashed, [])

    def test_a_save_and_a_tool_they_lack(self):
        page = self.table({"classes": [{"class": "fighter", "subclass": None, "level": 3}], "skills": []})
        self.call(skill=None, save="con", said=True, dc=12)
        self.shows(page, "Constitution save, DC 12", ASK)
        self.fall(page, 9)
        self.roll(page)
        self.shows(page, "Constitution save: 13, made it.", SAID)       # 9, Con 14 and the fighter's proficiency
        self.assertEqual([(e["payload"]["kind"], e["payload"]["label"]) for e in self.story("roll")], [("save", "Constitution save")])
        self.call(NEXT, tool="Thieves' Tools", skill="sleight of hand")
        self.shows(page, "Thieves' Tools with Sleight of Hand", ASK)
        self.shows(page, "Not proficient with Thieves' Tools, so no bonus from them.", ASK)
        self.assertEqual(page.crashed, [])

    def test_nobody_else_is_asked_and_the_dm_typing_ends_it(self):
        page = self.table()
        self.keep("characters", hero("ann", "Ann Reed"))
        self.call(hid="ann")
        self.call(NEXT, said=True, dc=10)
        self.shows(page, "Stealth, DC 10", ASK)
        self.assertEqual(page.locator(ASK).count(), 1)
        self.assertNotIn("Ann", page.inner_text("main"))
        out = self.post("/api/events", [{"id": "ans-dm-1", "type": "check_answered", "characterId": "kim", "payload": {
            "call": NEXT, "throw": None, "n": 0, "total": 11, "nat": None, "by": "dm", "with": None}}], token=self.dm)
        self.assertEqual(out.status, 200, out.body)
        self.shows(page, "Stealth: 11, made it.", SAID)
        self.assertEqual(page.locator(ASK).count(), 0)


class Sending(Phone):
    def stored(self, page):
        return page.evaluate("() => JSON.stringify([sessionStorage, localStorage].map((s) => Object.fromEntries(Object.entries(s))))")

    def test_a_reload_between_the_dice_and_the_sending_rolls_nothing_again(self):
        page = self.table()
        self.call()
        self.shows(page, "The DM asks", ASK)
        self.cut(page)
        self.fall(page, 11, 3, 3, 3)
        self.roll(page)
        self.shows(page, "Kim Ironhand rolled 16. It has not reached the DM yet.", ASK)
        self.assertEqual(self.answers(), [])
        kept = json.loads(page.evaluate("() => sessionStorage.getItem('toonanvil.checkroll')"))
        self.assertEqual([(k, v["total"], v["n"], v["sent"]) for k, v in kept], [(f"{CALL}|kim", 16, 0, False)])
        self.mend(page)
        page.reload()
        self.shows(page, "Stealth: 16, the DM has it.", SAID)
        self.came(lambda: [(e["id"], e["payload"]["total"], e["payload"]["throw"]) for e in self.story("check_answered")],
                  [(kept[0][1]["id"], 16, kept[0][1]["throw"])])
        self.assertEqual(page.locator(ASK).count(), 0)

    def test_send_it_again_sends_the_same_line(self):
        page = self.table()
        self.call()
        self.shows(page, "The DM asks", ASK)
        # The line is written and the answer is lost on its way back.
        lost = []

        def lose(route):
            if route.request.method != "POST" or "check_answered" not in (route.request.post_data or "") or lost:
                return route.fallback()
            lost.append(self.post("/api/events", json.loads(route.request.post_data), token=self.kim).status)
            return route.abort()
        page.route("**/api/events", lose)
        # Nor can it read the log just now, to see that the line is there.
        page.route("**/api/events?**", lambda r: r.abort() if r.request.method == "GET" else r.fallback())
        self.fall(page, 11)
        self.roll(page)
        self.shows(page, "It has not reached the DM yet.", ASK)
        self.assertEqual((lost, len(self.story("check_answered"))), ([200], 1))
        page.unroute("**/api/events")
        sent = []
        page.on("request", lambda r: sent.append(json.loads(r.post_data)[0]["id"]) if r.method == "POST" and "check_answered" in (r.post_data or "") else None)
        self.press(page, "Send it again", ASK)
        self.shows(page, "Stealth: 16, the DM has it.", SAID)
        self.assertEqual(sent, [e["id"] for e in self.story("check_answered")])
        page.unroute("**/api/events?**")
        self.assertEqual(self.answers(), [(16, 0, "player", None)])
        self.assertEqual(page.crashed, [])

    def test_a_second_phone_is_told_and_shows_the_first_total(self):
        page = self.table()
        other = self.open("now", token=self.kim)
        self.call(said=True, dc=15)
        self.shows(page, "The DM asks", ASK)
        self.shows(other, "The DM asks", ASK)
        # The second phone has not heard of the first one's answer when it rolls.
        other.route("**/api/changes**", lambda r: r.abort())
        other.route("**/api/stream**", lambda r: r.abort())
        # A wait that was open already may still answer: then it cannot read the log.
        other.route("**/api/events?**", lambda r: r.abort() if r.request.method == "GET" else r.fallback())
        self.fall(page, 12)
        self.roll(page)
        self.shows(page, "Stealth: 17, made it.", SAID)
        self.fall(other, 2)
        self.roll(other)
        self.told(other, "You have sent a total for this already")
        for road in ("**/api/changes**", "**/api/stream**", "**/api/events?**"):
            other.unroute(road)
        self.post("/api/table/giving", {"open": True}, token=self.dm)     # the next news of any kind reads again
        self.shows(other, "Stealth: 17, made it.", SAID)
        self.assertEqual(self.answers(), [(17, 0, "player", None)])

    def test_a_check_that_is_over_is_said_and_a_kept_dc_is_nowhere(self):
        page = self.table()
        self.call()
        self.shows(page, "The DM asks", ASK)
        asked = []
        page.on("request", lambda r: asked.append(f"{r.url} {r.post_data or ''}"))
        page.on("response", lambda r: asked.append(r.text()) if "/api/" in r.url and r.status < 400 else None)
        # The DM has finished, and this phone cannot read that just now: what it showed last stays.
        page.route("**/api/events?**", lambda r: r.abort() if r.request.method == "GET" else r.fallback())
        self.close()
        page.wait_for_timeout(600)
        self.fall(page, 11)
        self.roll(page)
        self.told(page, "This check is over")
        self.assertEqual(page.locator(ASK).count(), 1)
        # The next news of any kind reads again.
        page.unroute("**/api/events?**")
        self.post("/api/table/giving", {"open": True}, token=self.dm)
        self.until(page, f"() => !document.querySelector({json.dumps(ASK)})")
        self.assertEqual(self.answers(), [])
        # Nothing this phone holds or asked for names a DC, or how anything went.
        for text in (*asked, self.stored(page), page.inner_text("body")):
            self.assertNotRegex(text, re.compile(r'"dc":\s*\d|passed|"pass"', re.I), text[:300])


class SecondTries(Phone):
    """Each one corrects the total the DM has. `n` says which is the newest."""

    def test_tactical_mind_inspiration_and_a_lent_die_each_send_the_new_total(self):
        page = self.table(inspiration=True, effects=[DIE])
        self.call(said=True, dc=28)
        self.shows(page, "The DM asks", ASK)
        self.fall(page, 2, 3, 1, 12)
        self.roll(page)
        self.came(self.answers, [(7, 0, "player", None)])
        if page.locator(f"{CARDS} .rc-more:visible").count():
            page.click(f"{CARDS} .rc-more")
        page.click(f"{CARDS} button:has-text('Tactical Mind')")
        self.came(self.answers, [(7, 0, "player", None), (10, 1, "player", "Tactical Mind")])
        page.click(f"{CARDS} button:has-text('Bardic Inspiration')")
        self.came(lambda: self.answers()[2:], [(11, 2, "player", "Tactical Mind and Bardic Inspiration")])
        page.click(f"{CARDS} button:has-text('Roll again')")
        self.came(lambda: self.answers()[3:], [(21, 3, "player", "Tactical Mind, Bardic Inspiration and Heroic Inspiration")])
        self.shows(page, "Stealth: 21, failed.", SAID)
        throws = {e["payload"]["throw"] for e in self.story("check_answered")}
        self.assertEqual(len(throws), 1)
        self.assertEqual(len({e["id"] for e in self.story("check_answered")}), 4)
        self.assertEqual(page.crashed, [])

    def test_tactical_mind_that_cannot_be_paid_brings_the_total_down_again(self):
        page = self.table()
        self.call()                                  # kept: only the player hears if that made it
        self.shows(page, "The DM asks", ASK)
        self.fall(page, 2, 6)
        self.roll(page)
        self.came(self.answers, [(7, 0, "player", None)])
        if page.locator(f"{CARDS} .rc-more:visible").count():
            page.click(f"{CARDS} .rc-more")
        page.click(f"{CARDS} button:has-text('Tactical Mind')")
        self.came(lambda: self.answers()[1:], [(13, 1, "player", "Tactical Mind")])
        self.shows(page, "Did that make it?", CARDS)
        # The use of Second Wind was spent on another screen meanwhile.
        # The hero cannot be saved, so the use of Second Wind cannot be spent: the d10 comes off again.
        page.route("**/api/characters**", lambda r: r.abort() if r.request.method != "GET" else r.fallback())
        page.click(f"{CARDS} button:text-is('Yes')")
        self.came(lambda: self.answers()[2:], [(7, 2, "player", "nothing added after all")])
        self.shows(page, "Stealth: 7, the DM has it.", SAID)

    def test_after_the_end_a_second_try_is_said_aloud(self):
        page = self.table()
        self.call()
        self.shows(page, "The DM asks", ASK)
        self.fall(page, 2, 6)
        self.roll(page)
        self.came(self.answers, [(7, 0, "player", None)])
        self.close()
        self.until(page, f"() => !document.querySelector({json.dumps(SAID)})")
        if page.locator(f"{CARDS} .rc-more:visible").count():
            page.click(f"{CARDS} .rc-more")
        page.click(f"{CARDS} button:has-text('Tactical Mind')")
        self.told(page, "The DM has finished with that check. Say your new total out loud.")
        self.assertEqual(self.answers(), [(7, 0, "player", None)])


class Hiding(Phone):
    """SRD 5.2.1, Hide: "You stop being hidden immediately after any of the following occurs: you make a sound louder
    than a whisper, an enemy finds you, you make an attack roll, or you cast a spell with a Verbal component." """

    ROGUE = {"classes": [{"class": "rogue", "subclass": None, "level": 3}],
             "abilities": {"str": 10, "dex": 16, "con": 12, "int": 12, "wis": 10, "cha": 10},
             "inventory": [{"id": "dag", "name": "Dagger", "kind": "weapon", "qty": 1, "equipped": True}]}

    def has(self):
        return [e["name"] for e in self.disk("characters", "kim").get("effects") or [] if not e.get("over")]

    def swing(self, page):
        page.evaluate("""async () => { const { getState } = await import('/core/store.js'); const x = await import('/modes/sheet/extras.js');
          const d = getState().derived; window.swung = await x.swing(d.attacks[0], d); }""")
        return page.evaluate("() => [window.swung.roll.advantage, window.swung.roll.faces.length]")

    def test_the_attack_that_ends_it_has_advantage_and_the_next_has_not(self):
        page = self.table(self.ROGUE, effects=[HIDDEN])
        you(page)
        self.shows(page, "Hidden", ".effects")
        self.assertEqual(self.swing(page), [True, 2])
        self.told(page, "You are not hidden any more: you made an attack roll.")
        self.came(self.has, [])
        self.until(page, "() => !document.querySelector('.effects')")
        self.assertEqual(self.swing(page), [False, 1])
        self.assertEqual(page.crashed, [])

    def test_supreme_sneak_leaves_it_to_the_dm(self):
        page = self.table({**self.ROGUE, "classes": [{"class": "rogue", "subclass": "thief", "level": 9}]}, effects=[HIDDEN])
        you(page)
        self.shows(page, "Hidden", ".effects")
        self.assertEqual(self.swing(page), [True, 2])
        self.told(page, "Supreme Sneak: the DM says if you are still hidden.")
        self.assertEqual(self.has(), ["Hidden"])

    def test_a_spell_with_words_ends_it_and_one_without_does_not(self):
        page = self.table(self.ROGUE, effects=[HIDDEN])
        you(page)
        self.shows(page, "Hidden", ".effects")
        come = """async (why) => { await (await import('/modes/sheet/extras.js')).comeOut(why); }"""
        spoken = """async () => { const { spokenOrAimed } = await import('/modes/sheet/cast.js');
          return [spokenOrAimed({ components: 'S, M' }, null), spokenOrAimed({ components: 'S' }, { kind: 'save' }),
            spokenOrAimed({ components: 'V, S' }, null), spokenOrAimed({ components: 'S' }, { kind: 'attack' }), spokenOrAimed({ components: 'V' }, { kind: 'attack' })]; }"""
        self.assertEqual(page.evaluate(spoken), [None, None, "words", "attack", "words"])
        page.evaluate(come, None)
        self.assertEqual(self.has(), ["Hidden"])
        page.evaluate(come, "words")
        self.told(page, "You are not hidden any more: that spell has words.")
        self.came(self.has, [])
        # Nobody who is not hidden hears of it.
        page.evaluate("() => { window.said.length = 0; }")
        page.evaluate(come, "attack")
        self.assertEqual(page.evaluate("() => window.said"), [])


if __name__ == "__main__":
    unittest.main()
