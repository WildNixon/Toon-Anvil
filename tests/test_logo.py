"""The logo: on both sides of the table, with its name, in a bar it fits, and offline.

SHOTS=<folder> keeps a picture of each place it stands in.
"""
from __future__ import annotations

import math
import os
import re
import unittest
from pathlib import Path

import tests.test_words as words
from tests._harness import ROOT
from tests.test_design import CLASSES
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
APP = ROOT / "app"
LOGO = APP / "assets/logo"
SHOTS = os.environ.get("SHOTS")
PHONE = {"width": 390, "height": 844}
# The logo as it is drawn: which file, whether it came, where it stands, and what it touches.
SEEN = """async (sel) => { const e = [...document.querySelectorAll(sel)].find((x) => x.getBoundingClientRect().width); if (!e) return null;
  const url = getComputedStyle(e).backgroundImage.match(/url\\("(.*)"\\)/)?.[1] || '', img = new Image(); img.src = url;
  const came = await img.decode().then(() => true, () => false), r = e.getBoundingClientRect();
  const kin = [...e.parentElement.children].filter((x) => x !== e && getComputedStyle(x).position !== 'fixed' && x.getBoundingClientRect().width).map((x) => x.getBoundingClientRect());
  const bar = document.querySelector('.topbar').getBoundingClientRect();
  return { file: url.split('/').pop(), came, name: e.getAttribute('aria-label'), role: e.getAttribute('role'), high: Math.round(r.height), wide: Math.round(r.width),
    shape: r.width / r.height, natural: img.naturalWidth / img.naturalHeight, inside: r.left >= 0 && r.right <= innerWidth && r.top >= 0,
    clear: kin.every((k) => k.left >= r.right + 4 || k.right <= r.left - 4 || k.top >= r.bottom || k.bottom <= r.top), bar: Math.round(bar.height),
    over: document.documentElement.scrollWidth - innerWidth }; }"""


class Files(unittest.TestCase):
    def test_each_is_small_named_and_works_offline(self):
        files = sorted(p.name for p in LOGO.iterdir())
        self.assertEqual(files, [f"forge-{n}.svg" for n in ("mark-dm", "mark-player", "stacked-player-light", "stacked-player", "words-dm-light", "words-dm", "words-player-light", "words-player")])
        shell = set(re.findall(r"^  '\./assets/logo/([^']+)',$", (APP / "sw.js").read_text(encoding="utf-8"), re.M))
        self.assertEqual(shell, set(files))
        css = (APP / "ui/design.css").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"assets/logo/([\w-]+\.svg)", css)), set(files), "a file nobody shows")
        for name in files:
            text = (LOGO / name).read_text(encoding="utf-8")
            self.assertLess(len(text), 4300, name)
            self.assertIn("<title>Toon Anvil</title>", text)
            self.assertNotRegex(text, r"<(script|image|text|style)|https?://(?!www\.w3\.org/2000/svg)")

    def test_no_id_stands_twice_even_side_by_side(self):
        ids = [i for p in LOGO.iterdir() for i in re.findall(r'\bid="([^"]+)"', p.read_text(encoding="utf-8"))]
        self.assertEqual(len(ids), len(set(ids)))

    def test_the_icons_come_from_the_mark(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        import make_icons as tool
        for name, size, how in (("forge-32.png", 32, {"part": .88, "corner": .19}), ("forge-180.png", 180, {"part": .72})):
            with Image.open(tool.OUT / name) as there:
                there = there.convert("RGBA")
                made = tool.draw_icon(size, **how)
                off = max(abs(a - b) for x, y in ((8, 8), (size // 2, size // 2), (size // 2, size * 3 // 4)) for a, b in zip(there.getpixel((x, y)), made.getpixel((x, y))))
                self.assertLess(off, 12, name)
        # What a launcher keeps for certain is a circle four fifths wide.
        with Image.open(tool.OUT / "forge-maskable.png") as mask:
            mask = mask.convert("RGB")
            ground = mask.getpixel((0, 0))
            far = max(math.hypot(x - 255.5, y - 255.5) for x in range(0, 512, 2) for y in range(0, 512, 2)
                      if max(abs(a - b) for a, b in zip(mask.getpixel((x, y)), ground)) > 40)
        self.assertLess(far, 512 * .4)
        self.assertGreater(far, 512 * .3)


class OnTheScreen(Screens):
    def seen(self, page, where, file, name):
        got = page.evaluate(SEEN, where)
        self.assertIsNotNone(got, f"no logo: {name}")
        self.assertEqual((got["file"], got["came"], got["name"], got["role"]), (file, True, "Toon Anvil", "img"), name)
        self.assertTrue(got["inside"] and got["clear"], f"{name}: {got}")
        self.assertLessEqual(got["over"], 0, name)
        self.assertAlmostEqual(got["shape"], got["natural"], delta=.05, msg=name)
        return got

    def picture(self, page, name, **look):
        if not SHOTS:
            return
        for theme in ("light", "dark"):
            page.evaluate("([t, c]) => { const d = document.documentElement.dataset; d.theme = t; if (c) d.class = c; }", [theme, look.get("cls")])
            page.wait_for_timeout(250)
            page.screenshot(path=str(Path(SHOTS) / f"in-{name}-{theme}.png"))

    def test_the_players_bar_has_room_for_it_in_every_class(self):
        page = self.open("pack")
        for width, height in ((1366, 768), (1000, 768)):
            page.set_viewport_size({"width": width, "height": height})
            for cls in CLASSES:
                page.evaluate("(c) => { document.documentElement.dataset.class = c; return document.fonts.ready.then(() => 1); }", cls)
                got = self.seen(page, ".brand", "forge-words-player.svg", f"{cls} at {width}")
                self.assertGreaterEqual(got["high"], 30)
                self.assertLessEqual(got["bar"], 58, "one row")
            if width == 1366:
                for cls in ("wizard", "cleric", "rogue", "fighter", "druid", "monk"):
                    self.picture(page, f"player-{cls}", cls=cls)
            else:
                self.picture(page, "player-1000", cls="bard")

    def test_the_desks_bar_wears_steel(self):
        self.keep("pages", {"id": "p1", "kind": "lore", "campaignId": "c", "name": "The Salt Bell", "shown": False, "parts": []})
        page = self.open("dm-screen", role="dm")
        for width, height, file in ((1366, 768, "forge-words-dm.svg"), (1000, 768, "forge-words-dm.svg"), (390, 844, "forge-mark-dm.svg")):
            page.set_viewport_size({"width": width, "height": height})
            got = self.seen(page, ".brand", file, f"the desk at {width}")
            self.assertLessEqual(got["bar"], 58, "one row")
            self.picture(page, f"dm-{width}")
        page.set_viewport_size({"width": 360, "height": 640})
        self.assertLessEqual(page.evaluate("document.querySelector('.find-open').getBoundingClientRect().right - innerWidth"), 0)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)

    def test_the_way_in_on_a_phone(self):
        ctx = words.link._browser.new_context(viewport=PHONE)
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.goto(self.base)
        page.wait_for_selector(".seat-cards")
        for theme, file in (("light", "forge-stacked-player-light.svg"), ("dark", "forge-stacked-player.svg")):
            page.evaluate("(t) => { document.documentElement.dataset.theme = t; }", theme)
            self.seen(page, ".welcome .logo", file, f"welcome, {theme}")
        self.picture(page, "phone-welcome")
        page.set_viewport_size({"width": 1366, "height": 768})
        self.picture(page, "wide-welcome")

    def test_the_heros_bar_keeps_its_height_and_the_pages_carry_the_logo(self):
        page = self.open("now")
        page.set_viewport_size(PHONE)
        page.wait_for_timeout(400)
        self.assertFalse(page.locator(".brand").is_visible())
        self.assertEqual(page.locator(".ribbon").bounding_box()["height"], 56)
        for cls in ("wizard", "cleric", "warlock", "barbarian"):
            self.picture(page, f"phone-now-{cls}", cls=cls)
        for mode in ("settings", "lobby"):
            page.goto(f"{self.base}/#{mode}")
            page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
            page.wait_for_timeout(500)
            page.evaluate("scrollTo(0, 0)")
            for theme, file in (("dark", "forge-words-player.svg"), ("light", "forge-words-player-light.svg")):
                page.evaluate("(t) => { document.documentElement.dataset.theme = t; }", theme)
                self.seen(page, "main .logo", file, f"{mode}, {theme}")
            self.assertEqual(page.locator("main .logo").count(), 1)
            for cls in ("wizard", "cleric", "warlock", "barbarian") if mode == "settings" else ("bard",):
                self.picture(page, f"phone-{mode}-{cls}", cls=cls)
        # On a wide screen the bar has it, and once is enough.
        page.set_viewport_size({"width": 1366, "height": 768})
        self.assertFalse(page.locator("main .logo").is_visible())

    def test_with_no_hero_the_mark_stands_in_the_heros_bar(self):
        (self.sandbox.data / "characters/kim.json").unlink()
        page = self.page(role="player")
        page.set_viewport_size(PHONE)
        page.goto(f"{self.base}/#now")
        page.wait_for_selector(".ribbon .logo")
        got = page.evaluate(SEEN, ".ribbon .logo")
        self.assertEqual((got["file"], got["came"]), ("forge-mark-player.svg", True))
        self.assertEqual(page.locator(".ribbon").bounding_box()["height"], 56)
        self.assertNotIn("Toon Anvil", page.locator("#who").aria_snapshot())
        self.picture(page, "phone-no-hero")


class AtTheDoor(Screens):
    def test_the_join_gate_has_it(self):
        self.request("POST", "/api/table/open", {"name": "DM", "campaignId": "c", "campaignName": "C"})
        ctx = words.link._browser.new_context(viewport=PHONE)
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.goto(self.base)
        page.wait_for_selector(".join-code")
        for size in (PHONE, {"width": 360, "height": 640}):
            page.set_viewport_size(size)
            got = page.evaluate(SEEN, ".welcome .logo")
            self.assertEqual((got["file"], got["came"], got["name"], got["inside"], got["clear"]), ("forge-words-player-light.svg", True, "Toon Anvil", True, True))
        page.set_viewport_size(PHONE)
        go = page.get_by_role("button", name="Join", exact=True).bounding_box()
        self.assertLessEqual(go["y"] + go["height"], 844, "Join is still on the first screen")
        OnTheScreen.picture(self, page, "phone-join")


if __name__ == "__main__":
    unittest.main()
