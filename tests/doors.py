"""Where things are on a player's phone, for the tests: the Hero stands behind six doors.

On a wide screen the same things stand in columns under three tabs, so a test that
looks at both asks here for the way. No check belongs in this file.
"""
from __future__ import annotations

PHONE = 980
TABS = {"spells": "Spells", "features": "Features"}


def on_phone(page) -> bool:
    return page.evaluate("async () => (await import('/ui/layers.js')).isPhone()")


def hub(page):
    """Back to the first screen of the Hero, from wherever in it."""
    # A screen that is being drawn has neither yet, and a page that was open comes back with it.
    page.wait_for_selector(".f-back, [data-door='checks']")
    if page.locator(".f-back").count():
        page.click(".f-back")
    page.wait_for_selector("[data-door='checks']")


def hero_page(page, door):
    """Open one of: checks, attacks, spells, features, defences, choices. On a wide screen its tab."""
    page.wait_for_selector(".hero-vitals, .f-back, main .tabs")
    if not on_phone(page):
        page.click(f"main .tabs button:text-is('{TABS.get(door, 'Numbers')}')")
        return
    hub(page)
    page.click(f"[data-door='{door}']")
    page.wait_for_selector(".f-back")


def check_page(page, name):
    """Skills, Abilities, Saves or Tools, behind the door Checks (and in the tab Checks of Now)."""
    page.click(f".f-pages button:text-is('{name}')")


def spell_card(page, name):
    """Open the card of a spell from the Spells page. Its main button is `.action-sheet .f-main`."""
    page.locator("main .f-row.spell", has=page.locator(f"strong:text-is('{name}')")).click()
    page.wait_for_selector(".action-sheet .f-main")


def cast(page, name):
    """Cast it the usual way: its card, and the button of the card."""
    spell_card(page, name)
    page.click(".action-sheet .f-main")


def roll_attack(page, name):
    """Roll an attack from the Attacks page: it is made ready in a sheet, and then rolled."""
    page.click(f"main button[aria-label='Roll {name}']")
    page.click(".action-sheet .f-main")


def roll_check(page, key):
    """Roll 'skill:stealth', 'ability:str' or 'save:dex' from the page it stands on."""
    page.click(f"main [data-keep='{key}']")
    page.click(".action-sheet .f-main")


def you(page):
    """What lies on the hero in hand: a press on them in the scene of Now or of the fight. A wide screen has it in sight."""
    if on_phone(page):
        page.click(".scene .room-one.is-me")
        page.wait_for_selector(".action-sheet .you-numbers")


class Doors:
    """Put before a class of tests whose own helpers know the old Hero: the same steps by the new doors."""

    def phone(self, who, token=None):
        page = self.open("sheet", token=token)
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_selector("main .hero-vitals")
        if not page.inner_text("main .f-title").startswith(who.title()):
            page.evaluate("(id) => import('/app.js').then((m) => m.selectCharacter(id))", who)
        self.shows(page, who.title(), "main .f-title")
        return page

    def cast(self, page, spell="Bless", level=None):
        """From its card, with the slot that is said there, or the one it stands on."""
        page.click("#modes [data-place='hero']")
        hero_page(page, "spells")
        spell_card(page, spell)
        if level is not None and page.locator(".action-sheet .f-ways").count():
            page.click(f".action-sheet .f-ways button:has-text('Level {level}')")
        page.click(".action-sheet .f-main")

    def overview(self, page):
        """Where what is on them stands, with the spell they hold."""
        page.click("#modes [data-place='hero']")
        hero_page(page, "defences")

    def anyway(self, page):
        """Yes to what a cast asks first. The first button of a sheet shuts it, so the answers are asked for by name."""
        page.locator(".action-sheet:has(.cast-asks) .sheet-act").first.click()
