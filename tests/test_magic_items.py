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


class Node(unittest.TestCase):
    """Something of the app, run in node."""

    def node(self, body, **given):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        done = subprocess.run(["node", "--input-type=module", "-e", JS + body + "})(); process.stdout.write(JSON.stringify(out));", ROOT.as_uri()],
                              input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout)


class Engine(Node):
    """The rules, in node."""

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

    def test_what_is_said_of_others_is_not_the_wearers(self):
        out = self.node("""return given.texts.map((text) => suggestForItem({ id: 'x', name: 'X', kind: 'Ring', text }).rules.filter((r) => r.sure).map((r) => `${r.effect.type} ${r.effect.value ?? r.effect.types ?? ''}`));""",
                        texts=["You gain a +1 bonus to AC. Creatures of your choice within 5 feet of you gain a +2 bonus to AC.",
                               "Each friendly creature within 10 feet of you has resistance to necrotic damage.",
                               "Enemies in the light have vulnerability to radiant damage.",
                               "The chain has AC 20, 30 hit points, and immunity to poison and psychic damage.",
                               "The blade ignores resistance to slashing damage.",
                               "You and friendly creatures within 10 feet of you have resistance to cold damage.",
                               "When a creature you can see is hurt, you have resistance to fire damage.",
                               "While wearing this ring, you have resistance to cold damage."])
        self.assertEqual(out, [["ac_bonus 1"], [], [], [], [], ["resistance cold"], [], ["resistance cold"]])

    def test_a_narrow_bonus_stays_narrow(self):
        out = self.node("""return given.texts.map((text) => suggestForItem({ id: 'x', name: 'X', kind: 'Ring', text }).rules.map((r) => [r.effect.type, r.effect.value, r.effect.attacks || r.effect.unless || '']));""",
                        texts=["You gain a +1 bonus to spell attack rolls and to the saving throw DCs of your sorcerer spells.",
                               "You gain a +2 bonus to damage rolls with unarmed strikes.",
                               "You gain a +1 bonus to damage rolls of spells that deal fire damage.",
                               "You gain a +2 bonus to death saving throws.",
                               "You gain a +2 bonus to Constitution saving throws to maintain concentration on spells.",
                               "Your hit point maximum increases by 2 for each level you have.",
                               "If you are wearing no armor and using no shield, you gain a +2 bonus to AC and saving throws."])
        self.assertEqual(out, [[["spell_attack", 1, ""], ["spell_dc", 1, ""]], [["damage_bonus", 2, "unarmed"]], [], [], [], [["hp_max", "2 * level", ""]],
                               [["ac_bonus", 2, "armor or shield"], ["save_bonus", 2, "armor or shield"]]])

    def test_numbers_that_go_by_the_hero(self):
        out = self.node("""const sash = read(given.sash), heart = read(given.heart), fists = read(given.fists);
          const plate = { id: 'p', ...carry({ ...equipment.armor.find((a) => /^Plate/.test(a.name)), kind: 'armor' }), equipped: true };
          const club = { id: 'c', ...carry({ ...equipment.weapons.find((w) => w.name === 'Club'), kind: 'weapon' }), equipped: true };
          const save = (pack) => sheet(hero(pack)).saves.wis.mod;
          const hurt = (pack, n) => sheet(hero(pack)).attacks.find((a) => a.name === n).damageBonus;
          const most = (pack) => { const d = sheet(hero(pack)); return d.hpMax ?? d.hp?.max ?? d.maxHp; };
          return [save([inPack(sash, on)]) - save([]), save([inPack(sash, on), plate]) - save([plate]), most([inPack(heart, on)]) - most([]),
            hurt([inPack(fists, on), club], 'Club') - hurt([club], 'Club'), hurt([inPack(fists, on), club], 'Unarmed Strike') - hurt([club], 'Unarmed Strike')];""",
                        sash="Bare Sash\nWondrous item, rare\nIf you are wearing no armor, you gain a +2 bonus to AC and saving throws.",
                        heart="Oxheart\nWondrous item, rare\nYour hit point maximum increases by 1 for each level you have.",
                        fists="Knuckle Wraps\nWondrous item, rare\nYou gain a +2 bonus to damage rolls with unarmed strikes.")
        self.assertEqual(out, [2, 0, 5, 0, 2])

    def test_dice_for_one_kind_of_foe(self):
        out = self.node("""return given.texts.map((text) => suggestForItem({ id: 'x', name: 'X', kind: 'Weapon (longsword)', text }).rules.map((r) => r.effect.when || ''));""",
                        texts=["When you hit a fiend or an undead with it, that creature takes an extra 2d10 radiant damage.",
                               "When you hit an undead with this sword, that creature takes an extra 3d6 radiant damage.",
                               "When you hit a dragon with this sword, the dragon takes an extra 2d6 fire damage.",
                               "When you hit a creature with this sword, that creature takes an extra 1d6 fire damage."])
        self.assertEqual(out, [["against a fiend or an undead"], ["against an undead"], ["against a dragon"], [""]])

    def test_one_or_more_charges_cost_one(self):
        out = self.node("""return given.texts.map((t) => suggestForItem({ id: 'x', name: 'Wand', kind: 'Wand', text: `This wand has 7 charges. ${t}` }).rules
          .filter((r) => r.effect.type === 'action_option').map((r) => r.effect.cost?.amount || 0));""",
                        texts=["While holding it, you can use an action to expend 1 or more of its charges to cast the burning hands spell (save DC 15) from it.",
                               "You can expend 1 or more charges to cast the healing word spell.",
                               "You can use an action to expend 1 to 3 charges to make a ranged spell attack.",
                               "You can use an action to cast the shield spell at will."])
        self.assertEqual(out, [[1], [1], [1], [0]])

    def test_a_save_says_what_failing_does(self):
        out = self.node("""const hit = given.texts.map((t) => suggestForItem({ id: 'x', name: 'X', kind: 'Weapon (longsword)', text: `When you roll a 20 on an attack roll made with this weapon, the target must succeed on a DC 15 Dexterity saving throw or ${t}.` }).rules[0].effect.text);
          const blade = read(given.blade); const h = hero([asWeapon(blade, 'Longsword', on)], { classes: [{ class: 'cleric', level: 5 }] });
          const d = sheet(h); return [hit, d.attacks.find((a) => a.name.startsWith('Knell')).hitSaves[0].saveDc === d.saveDcs[0].saveDc];""",
                        texts=["catch fire until the end of its next turn", "drop what it holds", "be blinded"],
                        blade="Knell\nWeapon (longsword), rare\nWhen you roll a 20 on an attack roll with this weapon, the target must succeed on a Constitution saving throw against your spell save DC or be stunned.")
        self.assertEqual(out, [["Catch fire until the end of its next turn.", "Drop what it holds.", "Be blinded."], True])

    def test_a_curse_is_kept_whole(self):
        out = self.node("""const seen = (r) => { const rec = { ...r, effects: suggestForItem(r).rules.map((x) => x.effect) }; const p = carry({ ...rec, kind: 'magic', itemKind: r.kind });
            return [Boolean(r.curse), /radiant|unwilling|cursed/i.test(p.text), (p.effects || []).some((e) => e.type === 'vulnerability'), /ember/i.test(p.text)]; };
          const head = "Gorefang\\nRing, rare (requires attunement)\\n";
          return [...given.texts.map((t) => seen(parseMagicItem(head + t, { name: 'Gorefang' }).record)),
            seen(fromJson(JSON.stringify({ name: 'Gorefang', type: 'Ring', rarity: 'rare', requires_attunement: 'requires attunement', desc: given.json })).results[0].record)];""",
                        texts=["Ember lives in it.\nCurse. This ring is cursed, and attuning to it extends the curse to you.\nWhile cursed, you have vulnerability to radiant damage.\nYou are unwilling to part with it.",
                               "Ember lives in it. Curse. While attuned to this ring, you have vulnerability to radiant damage.",
                               "Ember lives in it.\nCurse\nWhile attuned to this ring, you have vulnerability to radiant damage.",
                               "Ember lives in it. This ring is cursed. While attuned to this ring, you have vulnerability to radiant damage.",
                               "Curse. While attuned to this ring, you have vulnerability to radiant damage.\nEmber Sight. You can see an ember in the dark."],
                        json="Ember lives in it.\n\n**Curse.** While attuned to this ring, you have vulnerability to radiant damage.")
        self.assertEqual(out, [[True, False, False, True]] * 6)

    def test_a_staff_is_a_weapon_too(self):
        out = self.node("""const r = read(given.text); const sword = { id: 's', ...carry({ ...equipment.weapons.find((w) => w.name === 'Longsword'), kind: 'weapon' }), equipped: true };
          const raw = inPack(r, on); const dice = (pack) => sheet(hero([pack, sword])).riders?.length ?? sheet(hero([pack, sword])).damageRiders?.length;
          const made = magic.unmade(raw, { equipment, items: [] }); const it = { id: 'x', ...magic.forge(made.entries[0], made.bases[0], made), ...on };
          return [items.needsMaking(raw), made.bases.map((b) => b.name), it.bonus, sheet(hero([it, sword])).attacks.map((a) => a.name)];""",
                        text="Staff of the Cairn\nStaff, rare (requires attunement)\nThis staff can be wielded as a magic quarterstaff that grants a +2 bonus to attack and damage rolls made with it. When you hit a creature with this staff, it deals an extra 1d6 thunder damage.")
        self.assertEqual(out[:3], [True, ["Quarterstaff"], 2])
        self.assertIn("Staff of the Cairn", out[3])

    def test_a_jar_is_empty_after_its_last_dose(self):
        out = self.node("""const r = read(given.text); let h = hero([inPack(r, { qty: 2 })]); const seen = [];
          for (let n = 0; n < 6; n += 1) { const d = sheet(h); const a = d.actions.find((x) => x.consumes); const x = acts.useAction(a, h, d); if (x.error) { seen.push(x.error); break; }
            h = { ...h, ...x.patch }; seen.push([h.inventory[0]?.qty || 0, sheet(h).resources.find((p) => /Uses/.test(p.name))?.current ?? 0]); }
          return seen;""",
                        text="Tarwick Balm\nWondrous item, uncommon\nThis jar holds 3 uses of a thick syrup. As an action, you can swallow one use. You regain 2d8 + 2 hit points.")
        self.assertEqual(out, [[2, 2], [2, 1], [1, 3], [1, 2], [1, 1], [0, 0]])

    def test_two_powers_of_one_thing_work_side_by_side(self):
        out = self.node("""const fire = { type: 'resistance', types: ['fire'] }, wings = { type: 'speed_grant', mode: 'fly', value: 60 };
          let h = hero([]); for (const [minutes, e] of [[60, wings], [1, fire], [60, wings]]) h = { ...h, taken: items.take(h, 'Vane', { minutes, effects: [e] }) };
          return items.takenNow(h).map((t) => [t.minutes, t.effects[0].type]);""")
        self.assertEqual(sorted(out), [[1, "resistance"], [60, "speed_grant"]])

    PACKS = [{"id": "a", "name": "Wand", "effects": [{"type": "resource", "name": "Charges", "max": 7}]},
             {"id": "b", "name": "Wand", "effects": [{"type": "resource", "name": "Charges", "max": 7}]}]

    def test_charges_stay_with_their_thing(self):
        a, b = self.PACKS
        state = {"Wand: Charges": 0, "Wand (2): Charges": 5, "Rage": 1}
        cases = [[[b], state], [[a], state], [[], state], [[{**a, "name": "Rod"}, b], state], [[a, b], state]]
        want = [{"Wand: Charges": 5, "Rage": 1}, {"Wand: Charges": 0, "Rage": 1}, {"Rage": 1}, {"Rod: Charges": 0, "Wand: Charges": 5, "Rage": 1}, state]
        out = self.node("""return given.cases.map(([inventory, resourceState]) => items.settleCharges({ inventory: given.packs }, { inventory, resourceState }).resourceState);""", cases=cases, packs=self.PACKS)
        self.assertEqual(out, want)
        from tools.trading import settle_charges
        self.assertEqual([settle_charges({"inventory": self.PACKS}, {"inventory": i, "resourceState": s})["resourceState"] for i, s in cases], want)

    def test_numbers_said_together_turn_together(self):
        out = self.node("""const all = given.texts.map(([kind, text, key]) => { const r = parseMagicItem(`X\\n${kind}, rare\\n${text}`, { name: 'X' }).record; r.effects = suggestForItem(r).rules.map((x) => x.effect);
            const t = maker.turn(r, key, 2), s = maker.shift(r, 1); const show = (y) => [y.text.match(/\\+\\d/g).join(), y.bonus || 0, y.effects.map((e) => e.value).join()]; return [show(t), show(s)]; });
          return all;""",
                        texts=[["Ring", "You gain a +1 bonus to AC and saving throws while wearing this ring.", "value:ac_bonus"],
                               ["Ring", "You gain a +1 bonus to AC and saving throws while wearing this ring.", "value:save_bonus"],
                               ["Weapon (longsword)", "You gain a +1 bonus to attack and damage rolls made with this magic weapon. While holding this sword, you gain a +1 bonus to AC.", "bonus"]])
        self.assertEqual(out[0], [["+2", 0, "2,2"]] * 2)
        self.assertEqual(out[1], [["+2", 0, "2,2"]] * 2)
        self.assertEqual(out[2], [["+2,+1", 2, "1"], ["+2,+2", 2, "2"]])

    def test_bought_is_as_good_as_given(self):
        out = self.node("""const own = { ...read(given.bell), custom: true }; const shelf = carry({ ...own, kind: 'magic', itemKind: own.kind }); const bought = carry(shelf);
          const mine = { ...read(given.blade), custom: true, id: 'flame-tongue-custom', shadowed: 'flame-tongue' }, book = { id: 'flame-tongue', name: 'Flame Tongue', kind: 'Weapon (Any Melee Weapon)', text: '', rarity: 'Rare' };
          const pack = carry(carry({ ...mine, kind: 'magic', itemKind: mine.kind })); const forge = (list) => { const m = magic.unmade(pack, { equipment, items: list }); return magic.forge(m.entries[0], m.bases[0], m); };
          return [bought.text === own.text, bought.from, bought.attunementNote, pack.from, [[book, mine], [book]].map((l) => { const f = forge(l); return [f.bonus, f.effects?.length || 0, f.from]; })];""",
                        bell="Whispering Bell\nWondrous item, uncommon (requires attunement by a bard)\nWhen rung in moonlight the bell answers one question with a riddle.",
                        blade="Flame Tongue\nWeapon (longsword), rare\nYou gain a +2 bonus to attack and damage rolls made with this magic weapon. The sword deals an extra 1d6 cold damage on a hit.")
        self.assertEqual(out, [True, "whispering-bell", "a bard", "flame-tongue", [[2, 1, "flame-tongue"]] * 2])

    def test_words_and_rules_never_part(self):
        """Every dial of made items: read again, the words still say what the rules do."""
        out = self.node("""const c = (e) => JSON.stringify(e, (_, v) => (v && typeof v === 'object' && !Array.isArray(v) ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, v[k]])) : v));
          const same = (r) => { const now = new Set(suggestForItem(r).rules.map((x) => c(x.effect))); return r.effects.every((e) => now.has(c(e))); };
          const bad = []; for (let seed = 0; seed < 300; seed += 1) { const r = maker.makeItem({ seed });
            for (const k of maker.knobs(r)) if (!same(maker.turn(r, k.key, k.kind === 'dice' ? maker.nextDice(k.value, 1) : k.value + 1))) bad.push([seed, k.key]);
            for (const x of [maker.shift(r, 1), maker.shift(r, -1), ...maker.RARITIES.map((q) => maker.asRarity(r, q))]) if (!same(x)) bad.push([seed, x.rarity]); }
          return bad;""")
        self.assertEqual(out, [])

    def test_a_clause_is_read_for_itself(self):
        out = self.node("""return given.texts.map((text) => suggestForItem({ id: 'x', name: 'X', kind: 'Ring', text }).rules.filter((r) => r.sure && r.effect.type !== 'advantage_rule').map((r) => `${r.effect.type} ${r.effect.attacks || r.effect.abilities || ''}`.trim()));""",
                        texts=["While wearing this ring, you gain a +1 bonus to AC and saving throws, and you have advantage on Constitution saving throws to maintain concentration.",
                               "You gain a +1 bonus to saving throws, including death saving throws.",
                               "You gain a +1 bonus to attack and damage rolls made with weapons and unarmed strikes.",
                               "The wearer has resistance to fire damage.", "The wearer of this ring is immune to poison damage.",
                               "A creature wearing this cloak has a +1 bonus to AC.",
                               "While wearing this mask, you can speak with undead and have resistance to necrotic damage.",
                               "You can see creatures that are invisible and gain a +1 bonus to AC.",
                               "You can let one creature within 10 feet of you stand firm and have resistance to fire damage.",
                               "The creature has resistance to cold damage."])
        self.assertEqual(out, [["ac_bonus", "save_bonus"], ["save_bonus"], ["damage_bonus", "attack_bonus"], ["resistance"], ["immunity"],
                               ["ac_bonus"], ["resistance"], ["ac_bonus"], [], []])

    def test_a_cursed_foe_is_no_curse_on_the_thing(self):
        out = self.node("""const r = read(given.text); return [r.curse || null, r.effects.find((e) => e.type === 'resource').recharge];""",
                        text="Marker\nWeapon (longsword), rare\nThe sword has 3 charges. As an action, you can expend 1 charge to mark a foe within 60 feet. The marked creature is cursed for 1 minute. The sword regains all charges at dawn.")
        self.assertEqual(out, [None, "dawn"])

    def test_the_books_own_stay_the_books_own(self):
        """Every weapon and armour of the book, bought as a shop sells it, is asked for as the book says."""
        out = self.node("""const all = await json('compendium/magic-items.json'); const list = all.items || all;
          const names = (m) => m && [m.bases.map((b) => b.name), m.bonus];
          const mine = { id: 'flame-tongue-custom', shadowed: 'flame-tongue', custom: true, name: 'Flame Tongue', kind: 'Wondrous item', text: '' };
          const wrong = list.filter((m) => JSON.stringify(names(magic.unmade(carry(carry({ ...m, itemKind: m.kind, kind: 'magic' })), { equipment, items: [...list, mine] }))) !== JSON.stringify(names(magic.madeOn(m, equipment)))
            && !/^(?:weapon|armor)$/.test(m.kind));
          return [list.length > 100, wrong.map((m) => m.name)];""")
        self.assertEqual(out, [True, []])

    def test_a_staffs_plus_in_its_own_sentence(self):
        out = self.node("""const r = read(given.text); return magic.madeOn(r, equipment).bonus;""",
                        text="Ash Staff\nStaff, rare\nThis staff can be wielded as a magic quarterstaff. You gain a +2 bonus to attack and damage rolls made with this staff.")
        self.assertEqual(out, 2)

    def test_a_wand_is_not_filled_by_a_visit_to_the_chest(self):
        from tools import trading
        a, b = self.PACKS
        hero = {"id": "kim", "inventory": [{**a, "qty": 1}, {**b, "qty": 1}], "resourceState": {"Wand: Charges": 0, "Wand (2): Charges": 5}}
        chest = {"id": "party", "inventory": [], "currency": {}}
        side = lambda items, name: {"name": name, "coins": {}, "items": items}  # noqa: E731
        go = [side([{"id": "a", "name": "Wand", "qty": 1}], "Kim"), side([], "Chest")]
        (gone, kept), moved = trading.swap(go, [hero, chest], "t1")
        self.assertEqual([gone["resourceState"], kept["resourceState"]], [{"Wand: Charges": 5}, {"Wand: Charges": 0}])
        (home, empty), _, missing = trading.give_back(go, moved, [gone, kept])
        self.assertEqual([home["resourceState"], empty["resourceState"], missing], [{"Wand: Charges": 5, "Wand (2): Charges": 0}, {}, []])
        out = self.node("""const { swapHere, backHere } = await load('core/trade.js'); const [out, moved] = swapHere(given.go, given.bags, 't1'); const [back] = backHere(given.go, moved, out);
          return [...out, ...back].map((x) => x.resourceState);""", go=go, bags=[hero, chest])
        self.assertEqual(out, [gone["resourceState"], kept["resourceState"], home["resourceState"], {}])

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


class TheBook(Node):
    """The official items: their rules are ours, and each does on a hero what its words say."""

    BOOK = """const { withBookRules, isBare, asInBook, bookEntry } = items; const { magicPrice } = await load('modes/shop/stock.js');
      const rules = await json('item-effects.json'); const raw = await json('compendium/magic-items.json'); const book = withBookRules(raw, rules);
      const of = (n) => book.find((i) => i.name === n); const loot = await load('modes/dm/loot.js'); const tables = await json('dm-tables.json');
      const wear = (n, base) => { const m = of(n); const made = magic.madeOn(m, equipment); return { ...(made ? magic.forge(m, made.bases.find((b) => b.name === base) || made.bases[0], made) : inPack(m)), id: m.id, ...on }; };
      const wizard = (inv) => sheet({ ...hero(inv), classes: [{ class: 'wizard', level: 5 }], abilities: { str: 8, dex: 14, con: 14, int: 16, wis: 10, cha: 10 } });
      const seen = (d) => { const { inventory, attuned, carried, encumbrance, ...rest } = d; return JSON.stringify(rest); };
    """

    def test_every_item_has_rules_that_hold(self):
        out = self.node(self.BOOK + """const bad = []; let works = 0;
          if (JSON.stringify(Object.keys(rules).sort()) !== JSON.stringify(raw.map((i) => i.id).sort())) bad.push('not the same items');
          for (const m of book) { for (const e of m.effects || []) if (itemProblems(e).length) bad.push([m.id, e.type, itemProblems(e)]);
            if (items.rulesOn(m).length !== (m.effects || []).length) bad.push([m.id, 'a rule nobody hears']);
            const pools = new Set((m.effects || []).filter((e) => e.type === 'resource').map((e) => e.name));
            for (const e of m.effects || []) if (e.cost && !pools.has(e.cost.resource)) bad.push([m.id, 'charges it has not']);
            for (const p of pools) if (!m.effects.some((e) => e.cost?.resource === p)) bad.push([m.id, 'charges with no button']);
            if (/^(?:potion|elixir|philter)/i.test(m.name) && m.effects.some((e) => e.consumes && e.action === 'action')) bad.push([m.id, 'drinking is a bonus action']);
            const made = magic.madeOn(m, equipment); const plain = made ? hero([{ ...made.bases[0], kind: made.what === 'weapon' ? 'weapon' : 'armor', id: m.id, equipped: true }]) : hero([]);
            if (seen(sheet(plain)) !== seen(sheet(hero([wear(m.name)])))) works += 1;
            if (!m.text) bad.push([m.id, 'no words']); }
          return [bad, works, book.length];""")
        self.assertEqual(out[0], [])
        self.assertEqual(out[2], 307)
        self.assertGreater(out[1], 250)

    def test_what_they_do(self):
        out = self.node(self.BOOK + """const n = (d) => [d.ac, d.saves.wis.mod, d.spellcasting.attackBonus, d.spellcasting.saveDc]; const bare = n(wizard([])); const less = (d) => n(d).map((x, i) => x - bare[i]);
          const fire = wizard([wear('Staff of Fire')]); const at = (e) => sheet(hero([e])).attacks.find((a) => a.itemId === e.id); const rod = wear('Rod of Lordly Might');
          return [less(wizard([wear('Cloak of Protection')])), less(wizard([wear('Wand of the War Mage, +2')])),
            of('Staff of Fire').effects.filter((e) => e.cost).map((e) => e.cost.amount), at(wear('Weapon, +1', 'Longsword')).attackBonus - at({ ...equipment.weapons.find((w) => w.name === 'Longsword'), kind: 'weapon', id: 'l', equipped: true }).attackBonus,
            at(rod).attackBonus - at({ ...rod, effects: [] }).attackBonus];""")
        self.assertEqual(out, [[1, 1, 0, 0], [0, 0, 2, 0], [1, 3, 4], 1, 0])

    def test_a_curse_waits_and_old_copies_are_asked(self):
        out = self.node(self.BOOK + """const axe = of('Berserker Axe'); const got = wear('Berserker Axe', 'Greataxe');
          const old = { id: 'c', name: 'Cloak of Protection', kind: 'magic', rarity: 'Uncommon', attunement: true, ...on };
          const before = JSON.stringify(old); const calm = sheet(hero([old])).ac - sheet(hero([])).ac; const next = asInBook(old, bookEntry(old, book));
          return [Boolean(axe.curse), /curse/i.test(JSON.stringify([got.text, (got.effects || []).filter((e) => e.curse)])), isBare(old), calm, JSON.stringify(old) === before, sheet(hero([next])).ac - sheet(hero([])).ac];""")
        self.assertEqual(out, [True, False, True, 0, True, 1])

    def test_what_was_told_and_what_was_sold_long_ago(self):
        """A curse that was told survives the forge; an old potion can be brought up to date; an adventure's book is not told."""
        out = self.node(self.BOOK + """const shield = of('Shield of Missile Attraction'); const pack = asInBook({ id: 's', name: shield.name, kind: 'magic' }, shield, { told: true });
          const made = await magic.askMade(pack, { equipment, items: book }); const quiet = await magic.askMade({ ...asInBook(pack, shield), id: 's' }, { equipment, items: book });
          const potion = { id: 'p', name: 'Potion of Healing', kind: 'gear', qty: 2 }; const fed = asInBook(potion, bookEntry(potion, book));
          return [made.kind, made.text.includes(shield.curse), /curse/i.test(quiet.text), isBare(potion), isBare({ name: 'Rope', kind: 'gear' }), fed.qty, fed.effects.some((e) => e.heals), items.ruled({ ...of('Cloak of Protection'), custom: true, book: 'a-secret-adventure' }).book];""")
        self.assertEqual(out[:7], ["armor", True, False, True, False, 2, True])
        self.assertEqual(len(out), 8)
        self.assertIsNone(out[7])

    def test_a_potion_heals_who_drinks_it(self):
        out = self.node(self.BOOK + """const drink = of('Potion of Healing').effects.find((e) => e.heals); return [drink.heals.replace(/\\s/g, ''), drink.action];""")
        self.assertEqual(out, ["2d4+2", "bonus"])

    def test_official_prices(self):
        out = self.node(self.BOOK + """const { priceOn } = magic; const plus = of('Weapon, +1'); const made = magic.madeOn(plus, equipment); const sword = made.bases.find((b) => b.name === 'Longsword');
          return [...['Weapon, +1', 'Ammunition, +1', 'Potion of Healing', 'Cloak of Protection', 'Spell Scroll (Level 5)'].map((x) => magicPrice(of(x)) / 100), magic.forge(plus, sword, made).costCp / 100];""")
        self.assertEqual(out, [400, 200, 50, 400, 3000, 415])

    def test_hoards_leave_out_what_they_own(self):
        out = self.node(self.BOOK + """const twice = []; let plain = 0; const roll = (o) => loot.rollHoard({ tables, magicItems: book, cr: 8, ...o });
          for (let c = 0; c < 150; c += 1) { let inventory = [];
            for (let k = 0; k < 7; k += 1) { const seed = c * 100 + k; const h = roll({ seed, party: loot.partyHas([{ classes: [{ class: 'fighter' }], inventory }]) });
              if (!h.dry) for (const i of h.items) if (inventory.some((x) => x.inBook === i.id) && !/potion|scroll|ammunition/i.test(`${i.kind} ${i.name}`)) twice.push(i.name);
              inventory = loot.applyToCharacter({ inventory }, h).inventory; } }
          for (let seed = 0; seed < 60; seed += 1) if (JSON.stringify(roll({ seed })) === JSON.stringify(roll({ seed, party: null }))) plain += 1;
          return [twice, plain];""")
        self.assertEqual(out, [[], 60])

    def test_what_is_marked_as_official_is(self):
        """Nothing in the treasure says it is from the SRD unless a book of the SRD has it."""
        out = self.node(self.BOOK + """const h = Array.from({ length: 200 }, (_, seed) => loot.rollHoard({ tables, magicItems: book, cr: [2, 8, 14, 20][seed % 4], seed }));
          const names = new Set(raw.map((i) => i.name)); return [...new Set(h.flatMap((x) => [...x.items, ...x.valuables]).filter((i) => i.source === 'srd' && !names.has(i.name)).map((i) => i.name))];""")
        self.assertEqual(out, [])


class HowGood(Node):
    """Measured, weighed, charged and sent."""

    def test_measured_as_the_dice_fall(self):
        out = self.node("""const m = await load('homebrew/item-measure.js'); const { seededRng } = await load('core/rng.js');
          const r = { ...read(given.blade) }; const cap = read(given.cap); const say = (x, who) => m.measure(x, m.SAMPLES[who](5), { sources, equipment });
          const d = sheet({ ...m.SAMPLES.fighter(5) }); const rng = seededRng('m', 'x'); const off = [];
          for (const more of [{}, { advantage: true }, { critRange: 18 }]) { const a = { ...d.attacks.find((x) => x.name === 'Longsword'), ...more }; let sum = 0; const times = 200000;
            for (let i = 0; i < times; i += 1) { const hit = acts.rollAttack(a, d, { target: { ac: 15 }, rng }); if (hit.hit) sum += hit.total; } off.push(Math.abs(sum / times / m.perAttack(a, d, 15) - 1)); }
          const got = say(r, 'fighter'); return [Math.max(...off) < 0.01, Math.round((got.hit[1] - got.hit[0]) * 100), got.lines.length, say(cap, 'wizard').lines];""",
                        blade="Plain Good Sword\nWeapon (longsword), uncommon\nYou gain a +1 bonus to attack and damage rolls made with this magic weapon.",
                        cap="Humming Cap\nWondrous item, common\nThe cap hums when it is going to rain.")
        self.assertEqual(out, [True, 5, 1, []])

    def test_a_file_keeps_what_the_item_is(self):
        out = self.node("""const { itemFile, fromJson } = await load('homebrew/read-json.js'); const { parseMagicItem } = await load('homebrew/parse-content.js'); const back = (r, o) => fromJson(JSON.stringify(itemFile(r, o))).results[0].record;
          const [dusk, twice] = given.cards.map((c) => parseMagicItem(c).record);
          return [dusk.bonus, back(dusk).bonus, twice.text, twice.curse, back(twice).curse === twice.curse, JSON.stringify(itemFile(twice, { curse: false })), back(twice, { curse: false }).curse ?? null];""",
            cards=["Dusk Blade\nWeapon (longsword), rare\nYou have a +3 bonus to attack and damage rolls made with this weapon against Dragons.",
                   "Ember Blade\nWeapon (longsword), rare\nYou gain a +1 bonus to attack and damage rolls made with this magic weapon.\nCurse. You have Vulnerability to Fire damage.\nEmber. The blade sheds light.\nThis sword is cursed, and you are unwilling to part with it."])
        self.assertEqual(out[:2], [0, 0])
        self.assertIn("sheds light", out[2])
        self.assertNotIn("unwilling", out[2])
        self.assertIn("unwilling", out[3])
        self.assertTrue(out[4])
        self.assertNotRegex(out[5], "(?i)curse|unwilling")
        self.assertIsNone(out[6])

    def test_the_words_about_it_are_right(self):
        out = self.node("""const m = await load('homebrew/item-measure.js'); const { md } = await load('core/store.js'); const { describeEffect } = await load('homebrew/effects.js');
          const mail = { ...read(given.mail), custom: true }; const h = m.SAMPLES.fighter(8); const plate = { ...equipment.armor.find((x) => /^Plate/.test(x.name)), kind: 'armor', id: 'p', equipped: true };
          const six = maker.makeSeveral({ form: 'staff', rarity: 'Rare', seed: 7 }); const armour = maker.makeSeveral({ form: 'armour', rarity: 'Legendary', seed: 2 });
          return [m.measure(mail, { ...h, inventory: [...h.inventory, plate] }, { sources, equipment }).lines[0], md('cast *Fire Bolt* or 2 * 3 * 4 and **so**'), describeEffect({ type: 'hp_max', value: 'level' }),
            six.flatMap((r) => maker.tally(r).counted).filter((x) => /^(?:Bonus )?Action: /.test(x)), armour.flatMap((r) => (r.bonus ? maker.tally(r).not : [])).filter((x) => /bonus to AC/.test(x)), six.length, armour.length];""",
            mail="Ember Mail\nArmor (scale mail), rare\nYou have a +1 bonus to AC while wearing this armor.")
        self.assertRegex(out[0], r"^armour class 16 instead of 15 with a plain Scale Mail \(18 as they are now\)")
        self.assertEqual(out[1], "<p>cast <em>Fire Bolt</em> or 2 * 3 * 4 and <strong>so</strong></p>")
        self.assertEqual(out[2:], ["+1 hit point for each level", [], [], 6, 6])

    def test_an_item_they_have_is_not_worn_twice(self):
        out = self.node("""const m = await load('homebrew/item-measure.js'); const ring = { ...read(given.ring), custom: true }; const h = { ...m.SAMPLES.fighter(5) }; const pack = [...h.inventory, { ...inPack(ring), ...on }];
          const frozen = JSON.stringify(pack); const two = maker.turn(ring, 'value:ac_bonus', 2); const say = (r) => m.measure(r, { ...h, inventory: pack }, { sources, equipment }).lines[0];
          return [say(ring), say(two), JSON.stringify(pack) === frozen];""", ring="Ring of Quiet Walls\nRing, rare\nWhile wearing this ring, you gain a +1 bonus to AC.")
        self.assertRegex(out[0], "^armour class 12 instead of 11")
        self.assertRegex(out[1], "^armour class 13 instead of 11")
        self.assertTrue(out[2])

    def test_charges_as_worked_out_by_hand(self):
        out = self.node("""const c = await load('homebrew/charges.js'); const wand = { max: 7, regain: '1d6+1' }; const a = c.inPlay(wand); const b = c.inPlay(wand, { keep: 1 });
          return [a.uses, a.empty, a.breaks, b.breaks, 1 - b.uses / a.uses, c.chargesSay([{ type: 'resource', name: 'C', recharge: 'dawn', ...wand }, { type: 'action_option', name: 'x', cost: { resource: 'C', amount: 0 } }]), c.chargesSay([{ type: 'resource', name: 'C', recharge: 'dawn', ...wand }, { type: 'action_option', name: 'x', cost: { resource: 'C', amount: 1 }, lastCharge: 'dust' }]).split('. ').length];""")
        for got, want in zip(out[:5], [3.61, 0.283, 0.334, 0, 0.034]):
            self.assertAlmostEqual(got, want, delta=0.01)
        self.assertEqual(out[5:], [None, 2])

    def test_a_harder_save_and_more_damage_weigh_more(self):
        out = self.node("""const low = []; for (let seed = 0; seed < 300; seed += 1) { const r = maker.makeItem({ seed }); for (const k of maker.knobs(r)) if (k.key.startsWith('dc:') && !(maker.weigh(maker.turn(r, k.key, k.value + 1)).score > maker.weigh(r).score)) low.push([seed, k.key]); }
          const mass = (t) => maker.weigh({ kind: 'Ring', rarity: 'Rare', text: '', effects: [{ type: 'action_option', name: 'x', action: 'action', save: { ability: 'wis', dc: 15 }, text: t }] }).score;
          return [low, mass('Each creature within 60 feet must succeed on a saving throw or be charmed for 8 hours.') > mass('One creature must succeed on a saving throw or be charmed until the end of its next turn.')];""")
        self.assertEqual(out, [[], True])

    def test_the_line_says_what_it_does_not_know(self):
        out = self.node("""const r = read(given.t); const said = maker.verdictWords(r); return [said, maker.tally({ ...r, effects: [] }).counted.length + maker.tally({ ...r, effects: [] }).not.length > 1];""", t=CLOAK + " It smells of low tide.")
        self.assertRegex(out[0][0], r"^About \w+( \w+)?, give or take one\.$")
        self.assertIn("Not counted: It smells of low tide.", out[0])
        self.assertNotRegex(" ".join(out[0]), "Light for|more like")
        self.assertTrue(out[1])

    def test_the_weights_were_earned(self):
        """Out of sample, the weights beat both always saying Rare and the length of the text."""
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        done = subprocess.run(["node", str(ROOT / "tools" / "item_scale.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        rare, length, mine = [[float(x) for x in __import__("re").findall(r"([\d.]+)%|off ([\d.]+)", line) for x in x if x] for line in done.stdout.splitlines()[1:4]]
        self.assertTrue(mine[0] > max(rare[0], length[0]) and mine[1] > max(rare[1], length[1]) and mine[2] < min(rare[2], length[2]) and mine[3] >= length[3] + 5, done.stdout)

    def test_six_of_a_wish_are_six(self):
        out = self.node("""const few = []; const unread = []; for (const form of Object.keys(maker.FORM_NAMES)) for (const rarity of maker.RARITIES.slice(1)) { const six = maker.makeSeveral({ seed: 3, form, rarity });
            if (new Set(six.map((r) => [...r.made.powers].sort().join())).size !== 6) few.push([form, rarity]); for (const r of six) unread.push(...suggestForItem(r).words.slice(1)); }
          return [few, unread];""")
        self.assertEqual(out, [[], []])

    def test_as_strong_as_was_asked(self):
        out = self.node("""const off = []; for (const form of maker.CAN_AIM) for (const rarity of maker.RARITIES.slice(1)) for (const aim of Object.keys(maker.AIMS)) { let near = 0;
            for (let seed = 0; seed < 20; seed += 1) if (Math.abs(maker.weigh(maker.makeItem({ seed, form, rarity, aim })).score - maker.aimed(rarity, aim)) <= 0.25) near += 1; if (near < 16) off.push([form, rarity, aim, near]); }
          return [off, maker.makeItem({ seed: 1, form: 'wand', aim: 'strong' }).made.aim || null];""")
        self.assertEqual(out, [[], None])

    def test_sent_and_read_back(self):
        out = self.node("""const { itemFile } = await load('homebrew/read-json.js'); const back = (f) => fromJson(JSON.stringify(f)).results[0].record; const bad = [];
          for (let seed = 0; seed < 500; seed += 1) { const r = maker.makeItem({ seed }); if (JSON.stringify(itemFile(back(itemFile(r)))) !== JSON.stringify(itemFile(r))) bad.push(seed); }
          const r = read(given.flail); r.effects.push({ type: 'vulnerability', types: ['cold'], curse: true }); const quiet = itemFile(r, { curse: false });
          return [bad, back(itemFile(r)).curse === r.curse, /curse/i.test(JSON.stringify(quiet))];""", flail=FLAIL)
        self.assertEqual(out, [[], True, False])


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

    def test_the_dm_can_tell_a_curse(self):
        """The one button for it stands where the DM is, and the hero learns nothing before it is pressed."""
        page = self.bench()
        pack = page.evaluate("""async () => { const at = (p) => import(new URL(p, location.origin + '/')); const [magic, stock] = await Promise.all([at('modes/shop/magic.js'), at('modes/shop/stock.js')]);
          const books = await magic.smithy(); const axe = books.items.find((i) => i.name === 'Berserker Axe'); return { ...stock.carry({ ...axe, itemKind: axe.kind, kind: 'magic' }, 0), id: 'axe' }; }""")
        self.assertNotIn("curse", pack["text"].lower())
        self.keep("characters", {**self.disk("characters", "kim"), "inventory": [pack]})
        page = self.open("dm-world", role="dm")
        page.get_by_role("tab", name="Treasure").first.click()
        page.get_by_role("button", name="the curse of Berserker Axe").click()
        self.told(page, "knows the curse of Berserker Axe now")
        self.shot(page, "curse")
        (axe,) = self.disk("characters", "kim")["inventory"]
        self.assertIn("_Curse._", axe["text"])
        self.assertEqual(page.get_by_role("button", name="the curse of Berserker Axe").count(), 0)

    def test_nobody_gets_rich_on_plate(self):
        """What an item is made of is paid for, so half of its worth is never more than its price."""
        page = self.bench()
        out = page.evaluate("""async () => { const at = (p) => import(new URL(p, location.origin + '/')); const [magic, stock] = await Promise.all([at('modes/shop/magic.js'), at('modes/shop/stock.js')]);
          const books = await magic.smithy(); const armour = books.items.find((i) => i.name === 'Mithral Armor'); const asked = magic.askMade(stock.carry({ ...armour, itemKind: armour.kind, kind: 'magic' }, 60000), books, { price: (cp) => cp });
          await new Promise((r) => setTimeout(r, 300)); const b = [...document.querySelectorAll('.action-sheet button')].find((x) => /^Plate Armor/.test(x.textContent)); const said = b.textContent; b.click(); return [said, (await asked).costCp]; }""")
        self.assertEqual(out[1], 210000)
        self.assertEqual(out[0], "Plate Armor, 210 PP")

    def test_the_maker_offers_six(self):
        page = self.bench()
        panel = page.locator(".hb-maker")
        panel.get_by_label("What").select_option("ring")
        panel.get_by_label("How rare").select_option("Rare")
        panel.get_by_label("How strong").select_option("strong")
        panel.get_by_role("button", name="Six different ones").click()
        page.wait_for_selector(".hb-six .rule-line")
        self.assertEqual(panel.locator(".hb-six .rule-line").count(), 6)
        self.shot(page, "six")
        panel.get_by_role("button", name="Take ").first.click()
        page.wait_for_selector(".item-bench:has-text('give or take one')")
        page.wait_for_selector(".item-bench:has-text('Nearest in the official book')")
        self.until(page, "() => document.querySelector('.item-for > .fine')?.textContent.length > 10", None)
        self.shot(page, "strength")
        panel.get_by_label("What").select_option("wand")
        self.assertEqual(panel.get_by_label("How strong").count(), 0)

    def test_a_choice_outlives_a_new_name(self):
        page = self.bench()
        out = page.evaluate("""async (cloak) => {
          const at = (p) => import(new URL(p, location.origin + '/'));
          const [bench, maker, parse] = await Promise.all([at('homebrew/item-bench.js'), at('homebrew/item-maker.js'), at('homebrew/parse-content.js')]);
          const change = (record, more) => { const x = { record: structuredClone(record), looked: true }; const before = structuredClone(record); Object.assign(x.record, more); bench.reread(x, before); return x.record; };
          const food = maker.makeItem({ seed: 4, form: 'eaten', rarity: 'Rare', theme: 'fire' });
          const mantle = { ...parse.parseMagicItem(cloak, { name: 'Tidewalker Mantle' }).record, effects: [] };
          const blade = parse.parseMagicItem('New Blade\\nWeapon (longsword), rare\\nYou gain a +1 bonus to attack and damage rolls made with this magic weapon.', { name: 'New Blade' }).record;
          return [food.effects.length, change(food, { name: 'Grandmas Cake' }).effects.length, change(mantle, { name: 'Wet Coat' }).effects.length,
            change(mantle, { text: mantle.text.replace('+1', '+2') }).effects.length,
            blade.bonus, change({ ...blade, effects: [] }, { text: blade.text.replace('+1', '+2') }).bonus]; }""", CLOAK)
        self.assertEqual(out[0], out[1])
        self.assertGreater(out[0], 0)
        self.assertEqual(out[2:], [0, 0, 1, 2])

    def test_a_change_reaches_the_packs(self):
        charges = [{"type": "resource", "name": "Charges", "max": 5, "recharge": "dawn"}]
        self.keep("custom-items", {"id": "tick-wand", "name": "Tick Wand", "kind": "Wand", "rarity": "Rare", "custom": True,
                                   "text": "This wand has 5 charges and regains all expended charges daily at dawn.", "effects": charges})
        self.keep("custom-items", {"id": "cloak-of-protection", "name": "Cloak of Protection", "kind": "Wondrous item", "rarity": "Rare", "custom": True,
                                   "text": "You gain a +1 bonus to AC while wearing this cloak.", "effects": [{"type": "ac_bonus", "value": 1}]})
        kim = self.disk("characters", "kim")
        kim["inventory"] = [{"id": "w", "name": "Tick Wand", "from": "tick-wand", "kind": "magic", "qty": 1, "equipped": True, "effects": charges}]
        kim["resourceState"] = {"Tick Wand: Charges": 1}
        self.keep("characters", kim)
        page = self.bench()
        page.locator("details[data-keep='custom-items'] > summary").click()
        page.get_by_role("button", name="Give Cloak of Protection to a hero").click()
        self.told(page, "is in the pack of Kim Ironhand")
        page.get_by_role("button", name="Look at Cloak of Protection and change it").click()
        page.get_by_role("button", name="To armour class: more").click()
        page.locator(".hb-found:has-text('Cloak of Protection')").get_by_role("button", name="Save").click()
        self.told(page, "Changed for Kim Ironhand")
        pack = {i["name"]: i for i in self.disk("characters", "kim")["inventory"]}
        self.assertEqual(pack["Cloak of Protection"]["effects"][0]["value"], 2)

        page.get_by_role("button", name="Look at Tick Wand and change it").click()
        page.fill("[data-keep$=':name']", "Tock Wand")
        page.press("[data-keep$=':name']", "Tab")
        self.assertEqual(page.locator(".item-bench .rule-tick input:checked").count(), 1)
        page.get_by_role("button", name="Save Tock Wand").click()
        self.until(page, "() => !document.querySelector('.item-bench')", None)
        kim = self.disk("characters", "kim")
        self.assertIn("Tock Wand", [i["name"] for i in kim["inventory"]])
        self.assertEqual(kim["resourceState"], {"Tock Wand: Charges": 1})

    def test_none_of_these_is_an_answer(self):
        page = self.bench()
        self.drop_text(page, CLOAK)
        page.locator(".hb-found:has-text('Tidewalker Mantle')").get_by_role("button", name="Look at").click()
        while page.locator(".item-bench .rule-tick input:checked").count():
            page.locator(".item-bench .rule-tick input:checked").first.click()
        page.locator(".hb-found:has-text('Tidewalker Mantle')").get_by_role("button", name="Save").click()
        page.locator(".hb-found:has-text('Tidewalker Mantle')").get_by_role("button", name="Give").wait_for()
        self.assertEqual(self.disk("custom-items", "tidewalker-mantle").get("effects"), [])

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
