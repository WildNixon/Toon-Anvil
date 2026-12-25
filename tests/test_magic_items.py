"""Magic items: read from their words, made, tuned, given out, and working.

The items here are written for these tests. Each ends where the work is for:
at a number on the sheet, a die in a roll, or a charge that is gone.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from tests.test_link import hero
from tests.test_v36_homebrew import Bench
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent

FLAIL = """Bellringer
Weapon (flail), rare (requires attunement)
You gain a +1 bonus to attack and damage rolls made with this magic weapon. The flail deals an extra 1d6 thunder damage on a hit.
The flail has 4 charges and regains 1d4 expended charges daily at dawn. When you hit a creature with it, you can expend 1 charge to deal an extra 2d8 thunder damage to the target.
Curse. While attuned to this flail, you have vulnerability to psychic damage."""
CLOAK = """Tidewalker Mantle
Wondrous item, uncommon
While wearing this mantle, you have resistance to cold damage and gain a +1 bonus to saving throws. You have a swimming speed of 40 feet."""
LOAF = """Smith's Loaf
Wondrous item, common
As an action, you can eat this loaf. For 1 hour, you have resistance to fire damage."""
SHOUTED = """GRAVEL CROWN
WONDROUS ITEM, VERY RARE (REQUIRES ATTUNEMENT BY A DRUID)
While wearing this crown, your Constitution score is 19.

TIN WHISTLE
WONDROUS ITEM, COMMON
It sounds like a kettle."""

JS = """
const { readFile } = await import('node:fs/promises');
const at = process.argv[1]; const given = JSON.parse((await import('node:fs')).readFileSync(0, 'utf8'));
globalThis.fetch = async (u) => ({ ok: true, json: async () => JSON.parse(await readFile(new URL(u), 'utf8')) });
globalThis.location = { origin: '', hostname: 'localhost' };
const json = async (p) => JSON.parse(await readFile(new URL(`${at}/app/data/${p}`), 'utf8'));
const load = (p) => import(`${at}/app/${p}`);
const { derive } = await load('core/derive.js'); const items = await load('core/items.js');
const engine = await load('core/engine.js'); const acts = await load('core/heroacts.js');
const { cardsIn } = await load('homebrew/item-cards.js'); const { parseMagicItem } = await load('homebrew/parse-content.js');
const { suggestForItem } = await load('homebrew/item-rules.js'); const maker = await load('homebrew/item-maker.js');
const { itemProblems } = await load('homebrew/effects.js'); const { fromJson } = await load('homebrew/read-json.js');
const { carry } = await load('modes/shop/stock.js'); const magic = await load('modes/shop/magic.js');
const sources = { srdEffects: await json('srd-effects.json') };
for (const n of ['classes', 'species', 'backgrounds', 'feats']) sources[n] = await json(`compendium/${n}.json`);
const equipment = await json('compendium/equipment.json');
const read = (text) => { const r = parseMagicItem(text, { name: text.split('\\n')[0] }).record; r.effects = suggestForItem(r).rules.filter((x) => x.sure || x.effect.consumes).map((x) => x.effect); return r; };
const inPack = (r, more) => ({ id: r.id, ...carry({ ...r, kind: 'magic', itemKind: r.kind, magical: true }), ...more });
const asWeapon = (r, base, more) => { const made = magic.madeOn(r, equipment); return { id: r.id, ...magic.forge(r, made.bases.find((b) => b.name === base), made), ...more }; };
const hero = (inventory, more) => ({ id: 'x', name: 'X', classes: [{ class: 'fighter', level: 5 }], hp: { max: 40, current: 40 }, inventory,
  abilities: { str: 16, dex: 10, con: 12, int: 10, wis: 10, cha: 10 }, ...more });
const sheet = (h) => derive(h, sources);
const on = { equipped: true, attuned: true };
const out = await (async () => {"""


class Engine(unittest.TestCase):
    """The rules, in node."""

    def node(self, body, **given):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        done = subprocess.run(["node", "--input-type=module", "-e", JS + body + "})(); process.stdout.write(JSON.stringify(out));", ROOT.as_uri()],
                              input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout)

    def test_a_worn_thing_counts_and_a_packed_one_does_not(self):
        out = self.node("""const r = read(given.cloak);
          return [{}, { equipped: true }].map((o) => { const d = sheet(hero([inPack(r, o)])); return [d.resistances, d.saves.wis.mod, d.speeds.swim || 0]; });""", cloak=CLOAK)
        self.assertEqual(out, [[[], 0, 0], [["cold"], 1, 40]])

    def test_attunement_is_waited_for(self):
        out = self.node("""const r = read(given.flail);
          return [{ equipped: true }, on].map((o) => { const h = hero([asWeapon(r, 'Flail', o)]); const d = sheet(h); const a = d.attacks.find((x) => /Bellringer/.test(x.name));
            return [a.attackBonus, acts.extrasFor(d).filter((x) => x.fits(a)).map((x) => [x.dice, x.type, x.always, x.cost?.amount || 0]), d.resources.filter((p) => /Bellringer/.test(p.name)).length]; });""", flail=FLAIL)
        self.assertEqual(out[0], [6, [], 0])
        self.assertEqual(out[1], [7, [["1d6", "thunder", True, 0], ["2d8", "thunder", False, 1]], 1])

    def test_its_dice_stay_with_the_weapon_they_are_on(self):
        out = self.node("""const club = { id: 'c', ...carry({ ...equipment.weapons.find((w) => w.name === 'Club'), kind: 'weapon' }), equipped: true };
          const d = sheet(hero([asWeapon(read(given.flail), 'Flail', on), club]));
          return d.attacks.map((a) => [a.name, acts.extrasFor(d).filter((x) => x.fits(a)).length]);""", flail=FLAIL)
        self.assertEqual({n: k for n, k in out if n in ("Bellringer (Flail)", "Bellringer", "Club")},
                         {n: (0 if n == "Club" else 2) for n, _ in out if n in ("Bellringer (Flail)", "Bellringer", "Club")})
        self.assertIn(["Club", 0], out)

    def test_charges_are_spent_and_dawn_rolls_them_back(self):
        out = self.node("""const pack = [asWeapon(read(given.flail), 'Flail', on)]; let h = hero(pack); const name = sheet(h).resources.find((r) => /Bellringer/.test(r.name)).name;
          const spend = () => engine.spendResource(h, sheet(h), name);
          for (let n = 0; n < 4; n++) h = { ...h, resourceState: spend().resourceState };
          const dry = spend().error; const at = sheet(h).resources.find((r) => r.name === name).current;
          const { seededRng } = await load('core/rng.js');
          const night = engine.longRest(h, sheet(h), { rng: seededRng(3) });
          const after = sheet({ ...h, ...(night.patch || night.character || night) }).resources.find((r) => r.name === name).current;
          return [at, Boolean(dry), after];""", flail=FLAIL)
        self.assertEqual(out[:2], [0, True])
        self.assertIn(out[2], [1, 2, 3, 4])

    def test_a_curse_stays_with_the_dm_until_it_is_told(self):
        out = self.node("""const r = read(given.flail);
          return [r, { ...r, curseTold: true }].map((x) => { const i = asWeapon(x, 'Flail', on); return [JSON.stringify(i).includes('psychic'), 'curse' in i, sheet(hero([i])).vulnerabilities]; });""", flail=FLAIL)
        self.assertEqual(out, [[False, False, []], [True, False, ["psychic"]]])

    def test_a_loaf_is_eaten_out_of_the_pack_and_wears_off(self):
        out = self.node("""const h = hero([inPack(read(given.loaf), { qty: 2 })]); const d = sheet(h);
          const res = acts.useAction(d.actions.find((a) => a.consumes), h, d); const fed = { ...h, ...res.patch };
          return [d.resistances, fed.inventory[0].qty, sheet(fed).resistances, sheet({ ...fed, taken: items.later(fed, 30) }).resistances, sheet({ ...fed, taken: items.later(fed, 60) }).resistances];""", loaf=LOAF)
        self.assertEqual(out, [[], 1, ["fire"], ["fire"], []])

    def test_several_cards_on_one_page_in_capitals(self):
        out = self.node("""return cardsIn(given.text).cards.map((c) => { const { record: r } = parseMagicItem([c.name, c.typeLine, ...c.body].join('\\n'), { name: c.name });
          return [r.name, r.rarity, r.attunement, r.attunementNote, suggestForItem(r).rules.map((x) => x.effect.type)]; });""", text=SHOUTED)
        self.assertEqual(out, [["Gravel Crown", "Very Rare", True, "a druid", ["ability_set"]], ["Tin Whistle", "Common", False, None, []]])

    def test_what_lasts_an_hour_is_never_always_on(self):
        out = self.node("""return given.texts.map((t) => suggestForItem({ id: 'x', name: 'Tea', kind: 'Wondrous item', text: t }).rules.map((r) => [r.effect.type, r.effect.lays?.minutes, r.effect.lays?.effects.length]));""",
                        texts=["You can use an action to drink this tea. You then gain advantage on Dexterity (Stealth) checks for 1 hour.",
                               "You have advantage on Wisdom saving throws for 10 minutes after you ring the bell."])
        self.assertEqual(out, [[["action_option", 60, 1]], [["action_option", 10, 1]]])

    def test_charges_are_asked_for_whatever_the_spell_is_called(self):
        out = self.node("""return given.texts.map((t) => suggestForItem({ id: 'x', name: 'Rod of Oaks', kind: 'Rod', text: `The rod has 6 charges and regains 1d6 expended charges daily at dawn. ${t}` }).rules
          .filter((r) => r.effect.type === 'action_option').map((r) => [r.effect.name, r.effect.action, r.effect.cost?.amount || 0]));""",
                        texts=["You can use an action to expend 2 of its charges to cast the barkskin spell from it.",
                               "You can use a bonus action to expend 1 of its charges to cast the shield of faith spell from it, targeting only yourself.",
                               "You can expend 1 to 3 of its charges as an action to cast either the entangle or thunderwave spell from it."])
        self.assertEqual(out, [[["Cast Barkskin", "action", 2]], [["Cast Shield of Faith", "bonus", 1]],
                               [["Cast Entangle", "action", 1], ["Cast Thunderwave", "action", 1]]])

    def test_armour_by_an_ability(self):
        out = self.node("""const r = read(given.text); return [8, 14, 20].map((wis) => { const h = hero([asWeapon(r, 'Chain Shirt', on)]); h.abilities = { ...h.abilities, wis }; return sheet(h).ac; });""",
                        text="Rootmail\nArmor (chain shirt), rare\nWhile wearing this armor, you gain a bonus to your AC equal to your Wisdom modifier (max 2).")
        self.assertEqual([n - out[0] for n in out], [0, 2, 2])

    def test_magic_arrows_do_not_sharpen_the_sword(self):
        out = self.node("""const r = read(given.text); const club = { id: 'c', ...carry({ ...equipment.weapons.find((w) => w.name === 'Club'), kind: 'weapon' }), equipped: true };
          const hit = (o) => sheet(hero([inPack(r, on), club], o)).attacks.find((a) => a.name === 'Club').attackBonus;
          return hit({ toggles: { 'fletcher-s-friend-ammo': 'yes' } }) - hit();""",
                        text="Fletcher's Friend\nWondrous item, rare\nYou gain a +2 bonus to attack and damage rolls made with these magic arrows.")
        self.assertEqual(out, 2)

    def test_what_only_counts_sometimes_is_never_always_on(self):
        texts = ["Hill Splitter\nWeapon (maul), rare\nThe maul deals an extra 2d6 bludgeoning damage against creatures made of stone.",
                 "Twin Thorn\nWeapon (dagger), rare\nYou gain a +2 bonus to attack and damage rolls made with this magic weapon while you are in dim light."]
        out = self.node("""return given.texts.map((t, n) => { const d = sheet(hero([asWeapon(read(t), ['Maul', 'Dagger'][n], on)])); const a = d.attacks[0];
          return [a.attackBonus, acts.extrasFor(d).filter((x) => x.always).length]; });""", texts=texts)
        self.assertEqual(out, [[6, 0], [6, 0]])

    def test_a_turned_number_is_turned_in_the_words_and_in_the_rules(self):
        out = self.node("""const { cost } = {}; const r = read(given.flail); const up = maker.shift(r, 1);
          const canon = (l) => l.map((e) => JSON.stringify(Object.entries(e).sort())).sort();
          return [up.bonus, /\\+2 bonus/.test(up.text), /5 charges/.test(up.text), up.effects.find((e) => e.type === 'resource').max,
            JSON.stringify(canon(up.effects)) === JSON.stringify(canon(suggestForItem(up).rules.filter((x) => x.sure).map((x) => x.effect))), JSON.stringify(maker.shift(up, -1)) === JSON.stringify(r)];""", flail=FLAIL)
        self.assertEqual(out[:3], [2, True, True])
        self.assertEqual((int(out[3]), out[4]), (5, True))

    def test_made_items_work_as_written(self):
        out = self.node("""const wrong = [];
          for (let seed = 1; seed <= 400; seed++) { const r = maker.makeItem({ seed });
            if (r.effects.some((e) => itemProblems(e).length)) wrong.push([seed, 'rule']);
            if (JSON.stringify(r) !== JSON.stringify(maker.makeItem({ seed }))) wrong.push([seed, 'not the same twice']);
            if (!(r.rarity === 'Common' ? ['fits', 'words'] : ['fits']).includes(maker.weigh(r).verdict)) wrong.push([seed, 'strength']);
            const made = magic.madeOn(r, equipment); sheet(hero([made ? asWeapon(r, made.bases[0].name, on) : inPack(r, on)])); }
          return wrong;""")
        self.assertEqual(out, [])

    def test_a_kept_item_comes_back_with_its_rules(self):
        out = self.node("""const r = read(given.flail); const [got] = fromJson(JSON.stringify(r)).results; return [got.record.kind, got.record.bonus, got.record.effects.length === r.effects.length, got.record.curse === r.curse,
          fromJson(JSON.stringify({ name: 'Odd', rarity: 'rare', text: 'x', effects: [{ type: 'nonsense' }, null, 7] })).results[0].record.effects];""", flail=FLAIL)
        self.assertEqual(out, ["Weapon (flail)", 1, True, True, []])

    def test_a_broken_item_does_not_take_the_sheet_down(self):
        self.node("""const bad = [null, 3, {}, { type: 'resource' }, { type: 'damage_rider', dice: 'lots' }, { type: 'toggle', key: 'a', options: 4 }, { type: 'action_option', name: 'x', lays: { effects: 'no' } }];
          sheet(hero([{ id: 'b', name: 'Bad', equipped: true, effects: bad }, { id: 'c', name: 'Worse', effects: 'x', equipped: true }], { taken: [null, { name: 'x' }] })); return 1;""")


class OnScreen(Bench):
    """Paste, look over, save, give, wear: and the sheet says so."""

    def shot(self, page, name):
        import os
        if os.environ.get("ITEM_SHOTS"):
            page.screenshot(path=f"{os.environ['ITEM_SHOTS']}/{name}.png", full_page=True)

    def drop_text(self, page, text):
        page.evaluate("""(text) => { const dt = new DataTransfer(); dt.items.add(new File([text], 'cards.txt', { type: 'text/plain' }));
          document.querySelector('[aria-label="Drop homebrew pages or PDF books"]').dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt })); }""", text)

    def test_from_words_to_the_sheet(self):
        page = self.bench()
        self.drop_text(page, CLOAK + "\n\n" + FLAIL)
        page.wait_for_selector(".hb-found:has-text('Tidewalker Mantle')")
        row = page.locator(".hb-found:has-text('Tidewalker Mantle')")
        row.get_by_role("button", name="Look at").click()
        page.wait_for_selector(".item-bench .rule-line")
        self.shot(page, "bench")
        self.assertEqual(page.locator(".item-bench .rule-tick input:checked").count(), 3)
        page.get_by_role("checkbox", name="Resistance to cold").click()
        page.get_by_role("button", name="To saving throws: more").click()
        row.get_by_role("button", name="Save").click()
        row.get_by_role("button", name="Give").wait_for()
        saved = self.disk("custom-items", "tidewalker-mantle")
        self.assertEqual(sorted(e["type"] for e in saved["effects"]), ["save_bonus", "speed_grant"])
        self.assertIn("+2 bonus to saving throws", saved["text"])

        row.get_by_role("button", name="Give").click()
        self.told(page, "is in the pack of Kim Ironhand")
        (mantle,) = [i for i in self.disk("characters", "kim")["inventory"] if i["name"] == "Tidewalker Mantle"]
        self.assertEqual(len(mantle["effects"]), 2)

        kim = self.disk("characters", "kim")
        for i in kim["inventory"]:
            i["equipped"] = i["name"] == "Tidewalker Mantle"
        self.keep("characters", kim)
        sheet = self.page(role="player", last="kim")
        sheet.goto(f"{self.base}/#sheet")
        sheet.wait_for_selector("main [data-rendered='sheet'] .is-ac")
        sheet.get_by_role("tab", name="Inventory").first.click()
        about = sheet.locator(".item-about")
        about.locator("summary").click()
        self.assertEqual(about.locator("summary").inner_text(), "Working")
        self.until(sheet, "() => document.querySelectorAll('.item-about li').length === 2", None)
        self.shot(sheet, "pack")

    def test_make_one_and_keep_it(self):
        page = self.bench()
        page.select_option("[data-keep='maker:rarity']", "Rare")
        page.fill("[data-keep='maker:seed']", "12")
        page.click(".hb-maker button:text-is('Make one')")
        page.wait_for_selector(".hb-maker .item-bench")
        self.shot(page, "maker")
        page.locator(".hb-maker .hb-found").get_by_role("button", name="Save").click()
        page.locator(".hb-maker").get_by_role("button", name="Give").wait_for()
        self.assertEqual(page.crashed, [])


del Bench


if __name__ == "__main__":
    unittest.main()
