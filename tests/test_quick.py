"""The short ways: the quick button of a phone, a right click and the keys at the desk, and what is kept beside the fight."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from tests.test_cards import AtTheTable, setUpModule, tearDownModule  # noqa: F401
from tests.test_evening import FIGHT, FOE

QUICK = ".action-sheet[aria-label='Quick']"
SHOTS = os.environ.get("SHOTS")


class Short(AtTheTable):
    def picture(self, page, name):
        if SHOTS:
            page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))

    def phone(self, mode):
        page = self.open(mode, token=self.kim)
        page.set_viewport_size({"width": 360, "height": 740})
        page.wait_for_selector("#quick")
        return page

    def fight(self):
        pcs = [{"id": f"p{i}", "name": n, "side": "ally", "kind": "pc", "characterId": c, "ac": 15, "hp": 28, "hpMax": 28, "init": 18 - i, "conditions": []}
               for i, (c, n) in enumerate((("kim", "Kim Ironhand"), ("bo", "Bo Reed")))]
        self.keep("encounters", {**FIGHT, "combatants": [*pcs, {**FOE, "id": "f1", "name": "Goblin", "monsterId": "goblin-warrior", "init": 9}]})
        desk = self.open("dm-screen", role="dm", token=self.dm)
        desk.set_viewport_size({"width": 1366, "height": 768})
        desk.evaluate("() => { location.hash = '#dm-screen/combat'; }")
        desk.wait_for_selector(".combatant:has-text('Goblin')")
        return desk

    def test_attack_check_and_hit_points_from_the_pack(self):
        page = self.phone("pack")
        page.click("#quick")
        self.shows(page, "Unarmed Strike", QUICK)
        self.picture(page, "q-quick")
        page.click(f"{QUICK} button:has-text('Unarmed Strike')")
        self.shows(page, "Unarmed Strike", "#rollcards")
        self.until(page, "() => !document.querySelector('.action-sheet')")
        page.click("#quick")
        self.press(page, "Check or save", QUICK)
        page.click(".action-sheet .skill:has-text('Stealth')")
        self.shows(page, "Stealth", "#rollcards")
        page.click("#quick")
        self.press(page, "Hit points", QUICK)
        self.until(page, "() => document.activeElement.id === 'hp-amount'")
        self.assertEqual(page.crashed, [])

    def test_with_the_keyboard_and_not_where_it_has_no_place(self):
        page = self.phone("pack")
        page.focus("#quick")
        page.keyboard.press("Enter")
        page.wait_for_selector(QUICK)
        self.until(page, "() => document.activeElement.textContent === 'Check or save'")
        page.keyboard.press("Escape")
        self.until(page, "() => document.activeElement.id === 'quick'")
        page.evaluate("() => { location.hash = '#build'; }")
        self.until(page, "() => !document.querySelector('#quick')")
        desk = self.open("dm-screen", role="dm", token=self.dm)
        self.assertEqual(desk.locator("#quick").count(), 0)

    def test_a_right_click_on_a_fighter(self):
        desk = self.fight()
        desk.click(".combatant:has-text('Goblin') strong", button="right")
        self.assertEqual([t.split()[0] for t in desk.locator(".row-menu button").all_inner_texts()], ["Harm", "Heal", "Condition", "Reaction", "Move", "Notes"])
        self.picture(desk, "q-menu")
        desk.keyboard.press("Enter")
        self.until(desk, "() => document.activeElement.dataset.keep === 'amount:f1'")
        desk.click(".combatant:has-text('Goblin') strong", button="right")
        desk.click(".row-menu button:has-text('Notes')")
        desk.click(".action-sheet button:text-is('Stat block')")
        # Beside the fight, which is still there.
        self.shows(desk, "Goblin Warrior", ".beside")
        self.picture(desk, "q-beside")
        self.assertTrue(desk.locator(".combatant").first.is_visible())
        desk.keyboard.press("Escape")
        self.until(desk, "() => !document.querySelector('.beside').getClientRects().length")
        desk.click(".combatant:has-text('Bo Reed') strong", button="right")
        desk.click(".row-menu button:has-text('Notes')")
        desk.click(".action-sheet button:text-is('A word to their player')")
        self.assertEqual(desk.get_by_label("To", exact=True).evaluate("n => n.selectedOptions[0].textContent"), "Bo Reed")

    def test_the_keys_of_the_desk(self):
        desk = self.fight()
        desk.evaluate("() => document.activeElement.blur()")
        desk.keyboard.press("ArrowDown")
        self.until(desk, "() => document.querySelector('.is-picked')?.textContent.includes('Bo Reed')")
        desk.keyboard.press("d")
        self.until(desk, "() => document.activeElement.dataset.keep === 'amount:p1'")
        # While somebody types a key is a letter.
        desk.keyboard.type("5")
        desk.keyboard.press("n")
        self.until(desk, "() => document.querySelector('.combatant[aria-current]')?.textContent.includes('Kim Ironhand')")
        desk.keyboard.press("Enter")
        self.until(desk, "() => [...document.querySelectorAll('.combatant')].some((n) => /Bo Reed/.test(n.innerText) && /23\\/28/.test(n.innerText))")
        desk.evaluate("() => document.activeElement.blur()")
        desk.keyboard.press("n")
        self.until(desk, "() => document.querySelector('.combatant[aria-current]')?.textContent.includes('Bo Reed')")
        desk.keyboard.press("1")
        self.until(desk, "() => location.hash === '#dm-screen/main'")

    def test_find_keeps_it_beside(self):
        desk = self.fight()
        desk.keyboard.press("Control+k")
        desk.fill(".find input", "grappled")
        desk.click(".find button:text-is('Keep it beside')")
        self.shows(desk, "Grappled", ".beside")
        self.assertEqual(desk.locator(".find").count(), 0)
        desk.keyboard.press("2")
        self.shows(desk, "Grappled", ".beside")


if __name__ == "__main__":
    unittest.main()
