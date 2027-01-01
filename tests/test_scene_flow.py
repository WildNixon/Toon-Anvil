"""The way through the evening: short headings are put in with the scene above,
the scene and its fight are one switch, and a fight that is over leads on.

PICTURES=<folder> also leaves a picture of each.
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

import tests.test_desk_fits as fits
from tests.test_desk_fits import setUpModule, tearDownModule  # noqa: F401  (the browser is lent)
from tests.test_items import NODE, ask

_Desk = fits.Fits.__bases__[0]
CORE = """const s = await import(app + 'core/screen.js'), a = await import(app + 'core/adventure.js'), P = await import(app + 'core/pages.js'); const say = (x) => console.log(JSON.stringify(x));
  const made = (p) => { let m = null; for (const k of ['x']) { m = { ...p }; } return m; };
  const pg = (id, name, depth, text, more = {}) => { const p = { id, kind: 'lore', name, adventure: 'b', within: 'r', order: n++, depth, parts: text ? [{ id: id + 'p', text, who: 'dm' }] : [], ...more }; p.made = P.longHash(JSON.stringify([p.name, P.partsOf(p).map((x) => x.text)])); return p; }; let n = 0;
  const long = 'The road goes on past the mill and the old stones. '.repeat(20);
  const pages = [pg('c1', 'Chapter 1', 1, long), pg('a', 'The Yard', 2, long), pg('a1', 'The Well', 3, 'It is dry.'), pg('a2', 'The Shed', 3, 'Rakes and dust.'),
    pg('b', 'The Hall', 2, 'A DC 13 Wisdom (Perception) check hears the rats.'), pg('b1', 'The Hearth', 3, 'Cold ash.'), pg('c2', 'Chapter 2', 1, 'Later.'), pg('d', 'The Ford', 2, 'Water.')];"""


@unittest.skipUnless(NODE, "needs node")
class Short(unittest.TestCase):
    def test_short_headings_go_in_with_the_scene_above(self):
        got = ask(CORE + """const show = (list) => list.map((p) => [p.id, (p.joined || []).map((x) => x.id)]); const out = s.joinShort(pages);
          say([show(out), s.partsOf?.length ?? 0, out[1].parts.map((p) => p.text.slice(0, 12)), pages[1].parts.length, s.sceneWith(out, 'a2').id, s.sceneWith(out, 'nobody'), s.joinShort(pages)[1] === out[1],
            ...['2. The Wheel', 'B4. Cellar', 'Area 7', '1793 and after'].map((name) => s.joinShort([pages[0], { ...pages[2], name, made: P.longHash(JSON.stringify([name, [pages[2].parts[0].text]])) }]).length)])""")
        self.assertEqual(got[0], [["c1", []], ["a", ["a1", "a2"]], ["b", ["b1"]], ["c2", ["d"]]])
        self.assertEqual(got[2], ["The road goe", "**The Well**", "It is dry.", "**The Shed**", "Rakes and du"])
        self.assertEqual(got[3:7], [1, "a", None, True])
        self.assertEqual(got[7:], [2, 2, 2, 1], "a numbered place of the map stands alone")

    def test_the_dm_says_otherwise_and_what_was_worked_on_stands(self):
        got = ask(CORE + """const show = (list) => list.map((p) => p.id); const but = (id, fn) => show(s.joinShort(pages.map((p) => (p.id === id ? fn(p) : p))));
          say([but('a1', (p) => s.setJoins(p, false)), but('b', (p) => s.setJoins(p, true)), but('a1', (p) => ({ ...p, parts: [{ ...p.parts[0], text: 'It is dry, and I wrote this.' }] })),
            but('a2', (p) => ({ ...p, run: { lines: [{ id: 'l', tab: 'out', text: 'x' }] } })), but('c2', (p) => s.setJoins(p, true))])""")
        self.assertEqual(got, [["c1", "a", "a1", "b", "c2"], ["c1", "a", "c2"], ["c1", "a", "a1", "b", "c2"], ["c1", "a", "a2", "b", "c2"], ["c1", "a", "b"]])


class TheWay(_Desk):
    def shoot(self, page, name):
        if os.environ.get("PICTURES"):
            page.wait_for_timeout(300)
            page.screenshot(path=str(Path(os.environ["PICTURES"]) / f"{name}.png"))

    def test_in_and_out_of_the_fight_and_on(self):
        dm = self.full("out", fight=False, size=(1280, 680))
        self.assertEqual(dm.get_attribute("[data-keep='scr:to:scene']", "aria-pressed"), "true")
        self.assertRegex(dm.inner_text("[data-keep='scr:to:fight']"), r"foes? waits?")
        self.shoot(dm, "switch-out")
        dm.click("[data-keep='scr:to:fight']")
        dm.wait_for_selector(".combatant")
        dm.wait_for_selector("[data-keep='scr:to:fight'][aria-pressed='true']:has-text('ready to begin')")
        dm.click(".life-go")
        dm.wait_for_selector("[data-keep='scr:to:fight']:has-text('round 1')")
        dm.click("[data-keep='scr:to:scene']")
        dm.wait_for_selector(".scr-body[aria-label='Out of combat']")
        dm.click("[data-keep='scr:to:fight']")
        dm.wait_for_selector(".combatant")
        dm.on("dialog", lambda d: None)
        dm.click("button:text-is('Clear')")
        dm.wait_for_selector(".scr-after:has-text('The fight is over')")
        self.shoot(dm, "after-fight")
        dm.click("[data-keep='scr:after:next']")
        self.until(dm, "() => document.querySelector(\"[data-keep='scr:scene']\").value === 'after'")
        self.assertEqual(dm.crashed, [])

    def test_all_the_scenes_in_one_list(self):
        dm = self.full("out", fight=False)
        dm.click("[data-keep='scr:scenes']")
        dm.wait_for_selector(".scene-list [data-scene='after']")
        dm.click("[data-keep='scenes:in:after']")
        dm.wait_for_selector("[data-keep='scenes:out:after']")
        self.came(lambda: self.disk("pages", "after")["run"]["joins"], True)
        self.shoot(dm, "scene-list")
        dm.click("[data-keep='scenes:out:after']")
        dm.wait_for_selector(".scene-list [data-scene='after']")
        dm.click("[data-keep='scenes:go:after']")
        self.until(dm, "() => document.querySelector(\"[data-keep='scr:scene']\").value === 'after'")
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
