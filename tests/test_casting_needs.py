"""What a spell needs to be cast with, and what a hero speaks.

PICTURES=<folder> also leaves a picture of each page.
"""
from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

import tests.test_desk_fits as fits
from tests.test_desk_fits import setUpModule, tearDownModule  # noqa: F401  (the browser is lent)
from tests.test_items import NODE, ask

_Desk = fits.Fits.__bases__[0]
ROOT = Path(__file__).resolve().parent.parent
CORE = """const T = await import(app + 'core/tablerules.js'), D = await import(app + 'core/derive.js'), C = await import(app + 'core/casting.js'), G = await import(app + 'core/tongues.js');
  const { compendia, dataFile } = await import(app + 'core/db.js'); const book = await dataFile('table-rules.json'); const src = await compendia('classes', 'species', 'backgrounds', 'feats', 'equipment'); src.srdEffects = await dataFile('srd-effects.json');
  const say = (x) => console.log(JSON.stringify(x)); await C.loadMaterials();
  const lay = (how, seen = T.RULES_VERSION) => T.joinRules(book, { v: 1, seen, own: [], set: how ? { 'casting-needs': how === 'off' ? { on: false } : { on: true, settings: { how } } } : {} });
  const wiz = (more = {}) => ({ id: 'w', name: 'Wen', classes: [{ class: 'wizard', level: 3 }], abilities: { int: 16 }, inventory: [], spells: { prepared: ['sleep', 'shield'], known: [] }, ...more });
  const sand = { id: 'sleep', name: 'Sleep', level: 1, components: 'V, S, M', material: 'a pinch of sand' }, none = { id: 'shield', name: 'Shield', level: 1, components: 'V, S' };
  const go = (rules, hero, spell = sand, opts = {}) => { const d = D.derive(hero, { ...src, tableRules: rules }); const r = C.castNow(hero, d, spell, {}, opts); return [r.ok, r.reason, r.questions.map((q) => q.kind)]; };"""


@unittest.skipUnless(NODE, "needs node")
class Needs(unittest.TestCase):
    def test_shut_ask_and_not_counted(self):
        got = ask(CORE + """const bag = (name) => wiz({ inventory: [{ name, qty: 1 }] });
          say([go(lay('shut'), wiz()), go(lay('ask'), wiz()), go(lay('off'), wiz()), go(null, wiz()), go(lay('shut'), wiz(), none),
            ...['Component Pouch', 'Arcane Focus (orb)', 'Spellbook', 'Staff of Fire', 'Holy Symbol (amulet)'].map((n) => go(lay('shut'), bag(n))[0]),
            go(lay(null), wiz())[1], go(lay(null, 8), wiz())[1]])""")
        self.assertEqual(got[:5], [[False, "gear", []], [False, "ask", ["gear"]], [True, "ok", []], [False, "ask", ["gear"]], [True, "ok", []]])
        self.assertEqual(got[5:10], [True, True, True, True, False])
        self.assertEqual(got[10:], ["gear", "ask"], "a new table shuts, one that is going on asks")

    def test_the_dm_lets_one_through_and_an_answer_is_kept(self):
        got = ask(CORE + """const run = (rules, hero, opts) => C.castNow(hero, D.derive(hero, { ...src, tableRules: rules }), sand, {}, opts);
          const one = run(lay('shut'), wiz({ castPass: true })); const have = run(lay('ask'), wiz(), { agreed: ['gear'], remember: true });
          say([one.ok, 'castPass' in one.hero, run(lay('shut'), one.hero).reason, have.ok, have.hero.hasMaterials, run(lay('ask'), have.hero).ok, run(lay('shut'), have.hero).ok])""")
        self.assertEqual(got, [True, False, "gear", True, ["focus"], True, False])

    def test_what_they_speak(self):
        got = ask(CORE + """const d = (h) => D.derive(h, src).languages.map((l) => l.name);
          const rogue = { id: 'r', name: 'Rin', classes: [{ class: 'rogue', level: 1 }], abilities: {}, choices: { 'language-rogue': 'goblin' }, languages: ['Elvish'] };
          const two = [{ name: 'Rin', languages: D.derive(rogue, src).languages }, { name: 'Wen', languages: D.derive(wiz(), src).languages }];
          say([d(wiz()), d(rogue), G.stillToChoose(rogue), G.withTongue(rogue, 'Orc').languages, G.withoutTongue(rogue, 'elvish').languages, G.sharedWith('Common, Goblin; telepathy 60 ft.', two), G.sharedWith('Deep Speech', two), G.sharedWith('', two)])""")
        self.assertEqual(got[0], ["Common"])
        self.assertEqual(got[1], ["Common", "Thieves' Cant", "Goblin", "Elvish"])
        self.assertEqual(got[2:5], [1, ["Elvish", "Orc"], []])
        self.assertEqual(got[5], [{"name": "Common", "who": ["Rin", "Wen"]}, {"name": "Goblin", "who": ["Rin"]}])
        self.assertEqual(got[6:], [[{"name": "Deep Speech", "who": []}], []])

    def test_a_ready_hero_who_casts_has_what_it_takes(self):
        got = ask(CORE + """const P = await import(app + 'core/pregen.js'); src.spells = (await compendia('spells')).spells;
          say(P.forgeParty(8, src, 3).filter((h) => h.spells.prepared.length || h.spells.known.length).map((h) => [h.pregen, D.derive(h, { ...src, tableRules: lay('shut') }).castGear.lack]))""")
        self.assertTrue(got)
        self.assertEqual([x for x in got if x[1]], [])


class OnTheDesk(_Desk):
    def test_the_dms_page_has_both(self):
        dm = self.full("out", fight=False)
        wizard = {**self.disk("characters", "kim"), "id": "ada", "name": "Ada Thornbury", "classes": [{"class": "wizard", "subclass": None, "level": 3}], "inventory": []}
        self.keep("characters", wizard)
        dm.reload()
        dm.wait_for_selector("#modes [data-place='party']")
        dm.click("#modes [data-place='party']")
        dm.click("[data-keep='hero:tab:ada']")
        if os.environ.get("PICTURES"):
            dm.wait_for_timeout(600)
            dm.screenshot(path=str(Path(os.environ["PICTURES"]) / "needs-ada.png"))
        dm.click("[data-keep='hero:pass:ada']")
        self.came(lambda: self.disk("characters", "ada").get("castPass"), True)
        dm.select_option("[data-keep='tongue:add:ada']", "Draconic")
        self.came(lambda: self.disk("characters", "ada").get("languages"), ["Draconic"])
        if os.environ.get("PICTURES"):
            dm.locator("[data-keep='tongue:add:ada']").scroll_into_view_if_needed()
            dm.wait_for_timeout(300)
            dm.screenshot(path=str(Path(os.environ["PICTURES"]) / "needs-party.png"))
        dm.click("#modes [data-place='talk']")
        dm.wait_for_selector(".scr-body[aria-label='Talk']")
        self.assertIn("Draconic", dm.text_content(".scr-box[aria-label='Who speaks what']"))
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
