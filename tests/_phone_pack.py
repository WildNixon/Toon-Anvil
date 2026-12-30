"""How a test finds its way in the Pack and the Market of a phone: what was a button in a row is in the sheet of the thing."""
from __future__ import annotations

OWN = ".action-sheet .p-own"


def shut(page):
    """Close whatever sheet is open, as a thumb does."""
    # Asked and pressed in one go: a sheet may be closing by itself.
    while n := page.evaluate("() => { const all = document.querySelectorAll('.sheet-x'); all[all.length - 1]?.click(); return all.length; }"):
        page.wait_for_function("(n) => document.querySelectorAll('.sheet-x').length < n", arg=n)


def _open(page, row):
    shut(page)
    row.first.click()
    page.wait_for_selector(OWN)
    return page.locator(OWN).last


def thing(page, name, press=None):
    """Open the sheet of a carried thing; `press` is a button in it, by its name or by its words."""
    sheet = _open(page, page.locator(".p-thing", has_text=name))
    if press:
        by_name = sheet.locator(f"button[aria-label={press!r}]")
        by_name.or_(sheet.locator(f"button:text-is({press!r})")).first.click()
    return sheet


def ware(page, name):
    """Open the sheet of a thing on the shelf that is being looked at."""
    return _open(page, page.locator(".is-shop .p-ware", has_text=name))


def shop(page, name=None):
    """Go into a shop from the Market, or into the first."""
    shut(page)
    page.locator(".p-shop", has_text=name or "").first.click()
    page.wait_for_selector(".frame.is-shop")


def haggle(page):
    shut(page)
    page.click("[data-door='haggle']")
    page.wait_for_selector(f"{OWN} .haggle")


def trades(page):
    """The page behind "Give or trade"."""
    shut(page)
    if not page.locator(".is-trades").count():
        page.click("[data-door='trades']")
        page.wait_for_selector(".is-trades .trades")


def back(page):
    shut(page)
    page.click(".f-back")
    page.wait_for_selector(".f-back", state="detached")
