"""Hiding ends by itself at the DM's desk when the hidden one attacks or casts a spell with a Verbal component, and by nothing else.

SRD 5.2.1, Hide: "You stop being hidden immediately after any of the following occurs: you make a sound louder than a
whisper, an enemy finds you, you make an attack roll, or you cast a spell with a Verbal component."
"""
from __future__ import annotations

import unittest

import tests.test_checks_desk as desk
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

HIDDEN = desk.HIDDEN
ENDED = "[data-hide-ended='kim']"
GO = """async ([type, payload]) => { await (await import('/core/events.js')).log(type, payload); }"""


class Ends(desk.Table):
    def hide(self, who="kim", total=22):
        rec = self.disk("characters", who)
        rec["effects"] = [{"id": f"h-{who}", "key": "own:hidden", "name": "Hidden", "amount": total, "from": {"name": "the DM", "dm": True},
                           "time": {}, "rules": [{"type": "condition", "condition": "Invisible"}]}]
        self.keep("characters", rec)

    def has(self, who="kim"):
        return [e.get("amount") for e in self.disk("characters", who).get("effects", []) if e["key"] == "own:hidden" and not e.get("over")]

    def two(self, mode="dm-stage", phone="now"):
        page = self.opened(mode, self.dm, "dm")
        kim = self.opened(phone, self.kim, "player")
        self.heard_all(page)
        page.wait_for_timeout(300)                       # it has read what was there before
        return page, kim

    def says(self, page, words):
        self.shows(page, words, ENDED)

    def test_an_attack_from_the_phone_and_put_back(self):
        self.hide()
        self.hide("ada", 17)
        page, kim = self.two()
        self.shows(page, "An attack roll, or a spell with a Verbal component, ends it by itself.", HIDDEN)
        kim.click("[data-keep='cmd:0']")
        kim.wait_for_timeout(300)
        kim.click("[data-keep='ready:go']")
        self.came(self.has, [])
        self.says(page, "Kim Ironhand is not hidden any more: an attack roll.")
        self.assertEqual(self.has("ada"), [17])
        self.assertEqual(page.locator(ENDED).count(), 1)
        self.press(page, "Still hidden", ENDED)
        self.came(self.has, [22])
        self.until(page, "(l) => !document.querySelector(l)", ENDED)
        page.wait_for_timeout(900)
        self.heard_all(page)
        self.assertEqual(self.has(), [22], "the same attack does not end it twice")
        self.assertEqual(page.crashed + kim.crashed, [])

    def test_a_phone_that_does_not_end_it_itself(self):
        self.hide()
        page, kim = self.two()
        for quiet in (["spell_cast", {"spell": "Minor Illusion", "level": 0}], ["spell_cast", {"spell": "Mind Spike", "level": 2}],
                      ["roll", {"kind": "skill", "label": "Stealth", "total": 9}], ["damage_taken", {"amount": 3}]):
            kim.evaluate(GO, quiet)
        self.heard_all(page)
        page.wait_for_timeout(1200)
        self.assertEqual((self.has(), page.locator(ENDED).count()), ([22], 0))
        kim.evaluate(GO, ["spell_cast", {"spell": "Bless", "level": 1}])
        self.came(self.has, [])
        self.says(page, "Kim Ironhand is not hidden any more: Bless has a Verbal component.")
        self.press(page, "Good", ENDED)
        self.until(page, "() => !document.querySelector('[data-hidden]')")
        self.assertEqual(page.crashed, [])

    def test_a_silent_spell_that_rolls_to_hit(self):
        self.hide()
        page, kim = self.two()
        kim.evaluate(GO, ["spell_cast", {"spell": "Ice Knife", "level": 1}])
        self.came(self.has, [])
        self.says(page, "Kim Ironhand is not hidden any more: an attack roll.")

    def test_on_another_screen_the_dm_reads_it_too(self):
        self.hide()
        page, kim = self.two("dm-world")
        page.evaluate("""() => { window.said = []; new MutationObserver(() => window.said.push(document.querySelector('#toast').innerText)).observe(document.querySelector('#toast'), { childList: true, characterData: true, subtree: true }); }""")
        kim.evaluate(GO, ["attack", {"target": "Goblin"}])
        self.came(self.has, [])
        self.until(page, "() => window.said.some((s) => s.includes('Kim Ironhand is not hidden any more: an attack roll.'))")
        page.evaluate("() => { location.hash = 'dm-stage'; }")
        self.says(page, "Kim Ironhand is not hidden any more: an attack roll.")

    def test_found_and_then_an_attack_is_no_news(self):
        self.hide()
        page, kim = self.two()
        self.press(page, "Kim Ironhand is found", HIDDEN)
        self.came(self.has, [])
        kim.evaluate(GO, ["attack", {"target": "Goblin"}])
        self.heard_all(page)
        page.wait_for_timeout(1200)
        self.assertEqual(page.locator(ENDED).count(), 0)

    def test_supreme_sneak_is_the_dms_to_say(self):
        rec = self.disk("characters", "kim")
        self.keep("characters", {**rec, "classes": [{"class": "rogue", "subclass": "thief", "level": 9}]})
        self.hide()
        page, kim = self.two()
        kim.evaluate(GO, ["attack", {"target": "Goblin"}])
        self.says(page, "Kim Ironhand attacked. Supreme Sneak: you say if they are still hidden.")
        page.wait_for_timeout(1200)
        self.assertEqual((self.has(), page.locator(f"{ENDED} button:has-text('Still hidden')").count()), ([22], 0))


if __name__ == "__main__":
    unittest.main()
