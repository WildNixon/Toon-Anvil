"""A made item: what a recipe comes to, what it is called, what it costs, and
that it is still the same thing on a shelf and in a pack.

The rules are asked in node, as tests/test_items.py does, and held to numbers
worked out here. The last tests buy a made thing at the counter in a browser.
"""
from __future__ import annotations

import json
import re
import unittest

import tests.test_link as link
from tests import _phone_pack as pack
from tests.test_items import NODE, ROOT, ask, data
from tests.test_link import hero
from tests.test_market import SHOP, Screens as Shown

VALUES = {"Common": 10000, "Uncommon": 40000, "Rare": 400000, "Very Rare": 4000000, "Legendary": 20000000}
KINDS = {"w": "weapon", "a": "armor", "s": "shield", "o": "worn"}
# id: family, what it fits (by the first letters above), points, attunement, bonus
TABLE = {
    "edge-1": ("edge", "w", 2, 0, 1), "edge-2": ("edge", "w", 4, 0, 2), "edge-3": ("edge", "w", 8, 0, 3),
    "plate-1": ("plate", "a", 4, 0, 1), "plate-2": ("plate", "a", 8, 0, 2), "plate-3": ("plate", "a", 16, 0, 3),
    "boss-1": ("boss", "s", 2, 0, 1), "boss-2": ("boss", "s", 4, 0, 2), "boss-3": ("boss", "s", 8, 0, 3),
    "ward-1": ("ward", "o", 2, 1, 0), "ward-2": ("ward", "o", 8, 1, 0),
    "steady-1": ("steady", "o", 2, 1, 0), "steady-2": ("steady", "o", 8, 1, 0),
    "might-19": ("might", "o", 2, 1, 0), "might-21": ("might", "o", 4, 1, 0), "might-23": ("might", "o", 8, 1, 0),
    "hale-19": ("hale", "o", 4, 1, 0), "wit-19": ("wit", "o", 2, 1, 0), "proof": ("proof", "aso", 4, 1, 0),
    "climb": ("climb", "o", 2, 1, 0), "swim": ("swim", "o", 2, 0, 0), "hush": ("hush", "o", 2, 0, 0),
    "hawk": ("hawk", "o", 2, 0, 0), "quick": ("quick", "ws", 2, 1, 0),
    "glow": ("glow", "waso", 1, 0, 0), "clean": ("clean", "waso", 1, 0, 0), "north": ("north", "waso", 1, 0, 0),
}
TYPES = ["acid", "cold", "fire", "force", "lightning", "necrotic", "poison", "psychic", "radiant", "thunder"]

LOAD = """
const k = await import(app + 'modes/shop/making.js');
const s = await import(app + 'modes/shop/stock.js');
const m = await import(app + 'modes/shop/market.js');
const magic = await import(app + 'modes/shop/magic.js');
const items = await import(app + 'core/items.js');
const { slug } = await import(app + 'core/rules2024.js');
const books = { equipment: await read('compendium/equipment.json'), items: await read('compendium/magic-items.json') };
const say = (x) => console.log(JSON.stringify(x));
const quirk = { id: 'hums' };
const HUMS = 'It hums one low note when a door opens nearby.';
const make = (base, properties, more = {}) => k.makeItem({ base, quirk, ...more,
  properties: properties.map((p) => (typeof p === 'string' ? { id: p } : p)) }, books).item;
const draft = { id: 'shop-a1', name: 'W', type: 'general', size: 'city', holdBack: false, stock: [] };
const shelve = (item, more = {}) => s.editShelf(draft, { op: 'add', item: { ...item, id: 'thing' }, ...more }).stock[0];
const own = { id: 'moon-sash', name: 'Moon Sash', kind: 'magic', rarity: 'Rare', custom: true, costCp: 400000,
  attunement: false, text: 'It is always night in it.', effects: [{ type: 'ac_bonus', value: 1, needsArmor: false }] };
"""


def rules(script):
    return ask(LOAD + script)


def rarity(points):
    return next(name for least, name in ((16, "Legendary"), (8, "Very Rare"), (4, "Rare"), (2, "Uncommon"), (1, "Common"))
                if points >= least)


def setUpModule():
    if link.sync_playwright is None:
        return
    link._pw = link.sync_playwright().start()
    try:
        link._browser = link.gym.launch(link._pw)
    except Exception as exc:                                     # noqa: BLE001
        print(f"no browser, so the browser tests are skipped: {type(exc).__name__}")


def tearDownModule():
    link.close_browser()
    link._pw = link._browser = None


class TheDataFile(unittest.TestCase):

    def setUp(self):
        self.file = data("made-items.json")

    def test_the_numbers_are_the_ones_written_down(self):
        got = {p["id"]: (p["family"], set(p["fits"]), p["points"], p["asks"], p.get("bonus", 0)) for p in self.file["properties"]}
        want = {i: (family, {KINDS[c] for c in fits}, points, bool(asks), bonus)
                for i, (family, fits, points, asks, bonus) in TABLE.items()}
        self.assertEqual(got, want)
        self.assertEqual([p["types"] for p in self.file["properties"] if "types" in p], [TYPES])

    def test_every_id_is_there_once(self):
        for part, count in (("worn", 8), ("properties", 27), ("quirks", 16)):
            ids = [x["id"] for x in self.file[part]]
            self.assertEqual((len(ids), len(set(ids))), (count, count), part)

    def test_a_quirk_is_1_to_200_characters_and_no_two_are_alike(self):
        words = [q["words"] for q in self.file["quirks"]]
        self.assertEqual([w for w in words if not 1 <= len(w.strip()) <= 200 or w != w.strip()], [])
        self.assertEqual(len(set(words)), len(words))

    def test_a_name_is_one_propertys_alone(self):
        for part in ("front", "back"):
            names = [p[part] for p in self.file["properties"]]
            self.assertEqual(len(set(names)), len(names), part)

    def test_what_a_property_says_is_what_its_rule_does(self):
        names = {"str": "Strength", "con": "Constitution", "int": "Intelligence"}
        for p in self.file["properties"]:
            says = p["says"].replace("{N}", str(p.get("bonus") or next((e["value"] for e in p.get("effects", []) if "value" in e), "?")))
            with self.subTest(p["id"]):
                self.assertNotIn("+?", says)
                if p.get("bonus"):
                    self.assertIn(f"+{p['bonus']} bonus", says)
                    self.assertNotIn("effects", p)
                for e in p.get("effects", []):
                    if e["type"] == "ability_set":
                        self.assertTrue(says.startswith(f"Your {names[e['ability']]} is {e['value']} while you wear"), says)
                    elif e["type"] in ("ac_bonus", "save_bonus"):
                        self.assertIn(f"+{e['value']} bonus to {'Armor Class' if e['type'] == 'ac_bonus' else 'saving throws'}", says)
                    elif e["type"] == "advantage_rule":
                        self.assertIn(f"Advantage on {e['on']}", says)
                    elif e["type"] == "speed_grant":
                        self.assertIn("Climb Speed equal to your Speed" if e["mode"] == "climb" else f"Swim Speed of {e['value']} feet", says)
                    else:
                        self.assertEqual((e["type"], "{Type}" in says), ("resistance", True))


@unittest.skipUnless(NODE, "node is not installed")
class EverythingThatCanBeMade(unittest.TestCase):
    """Every base with every property that fits it, and with every two."""

    @classmethod
    def setUpClass(cls):
        cls.got = rules("""
          const all = k.MAKING.properties.flatMap((p) => (p.types ? p.types.map((type) => [p, { id: p.id, type }]) : [[p, { id: p.id }]]));
          const names = new Set([...books.equipment.weapons, ...books.equipment.armor, ...books.equipment.gear, ...books.items].map((x) => slug(x.name)));
          const out = { made: {}, bad: [], count: 0, bases: k.basesOf(books.equipment).map((b) => [b.id, b.fits, b.costCp, b.row === null]) };
          for (const b of k.basesOf(books.equipment)) {
            const fit = all.filter(([p]) => p.fits.includes(b.fits));
            const pairs = fit.flatMap((x) => fit.filter((y) => y[0].family !== x[0].family).map((y) => [x, y]));
            for (const parts of [...fit.map((x) => [x]), ...pairs]) {
              const recipe = { base: b.id, properties: parts.map(([, asked]) => asked), quirk };
              const { item, problems } = k.makeItem(recipe, books);
              out.count += 1;
              const ids = parts.map(([p]) => p.id).join('+');
              if (!item || problems.length) { out.bad.push([b.id, ids, problems]); continue; }
              const own = k.makeProblems({ ...recipe, name: item.name }, books);
              if (names.has(slug(item.name)) || own.length || /[{}]|undefined|null|  /.test(item.name + item.text)
                || (item.effects || []).some((e) => items.itemRuleProblems(e).length) || item.name.length > 80) out.bad.push([b.id, ids, item.name, own]);
              out.made[`${b.id}|${ids}`] = [item.rarity, item.costCp, item.attunement, item.bonus ?? 0, (item.effects || []).length, item.text.split('\\n\\n').length];
            }
          }
          say(out);""")

    def test_the_bases_are_the_books_and_eight_worn_things(self):
        bases = self.got["bases"]
        self.assertEqual({f: sum(b[1] == f for b in bases) for f in KINDS.values()}, {"weapon": 38, "armor": 12, "shield": 1, "worn": 8})
        self.assertEqual([b[0] for b in bases if b[3] != (b[1] == "worn") or (b[1] == "worn" and b[2] != 0)], [])

    def test_none_has_a_problem_a_hole_in_its_words_or_a_books_name(self):
        self.assertEqual(self.got["bad"], [])
        self.assertGreater(self.got["count"], 8000)

    def test_the_rarity_is_the_points_and_the_price_the_rarity_and_the_base(self):
        cost = {b[0]: b[2] for b in self.got["bases"]}
        for key, (kind, price, asks, bonus, effects, pieces) in self.got["made"].items():
            base, ids = key.split("|")
            rows = [TABLE[i] for i in ids.split("+")]
            want = rarity(sum(r[2] for r in rows))
            if (kind, price, asks, bonus, pieces) != (want, VALUES[want] + cost[base], any(r[3] for r in rows), sum(r[4] for r in rows), len(rows) + 1):
                self.fail(f"{key}: {(kind, price, asks, bonus, pieces)}")
            plain = {"glow", "clean", "north"}
            self.assertEqual(effects, sum(r[0] not in plain and not r[4] for r in rows), key)


@unittest.skipUnless(NODE, "node is not installed")
class ARecipe(unittest.TestCase):

    def test_three_things_word_for_word(self):
        ring, plate, sword = rules("""say([make('ring', ['ward-1', 'climb']), make('plate-armor', ['north', { id: 'proof', type: 'fire' }]),
          make('longsword', ['edge-1'], { quirk: { words: '  It sulks. ' }, name: ' The   Old\\tPromise ' })]);""")
        self.assertEqual(ring, {
            "name": "Watchful Ring of the Gecko", "kind": "magic", "base": "Ring", "rarity": "Rare", "costCp": 400000, "attunement": True,
            "magical": True, "made": True,
            "effects": [{"type": "ac_bonus", "value": 1, "needsArmor": False}, {"type": "speed_grant", "mode": "climb", "value": "equal"}],
            "text": "You gain a +1 bonus to Armor Class while you wear this.\n\nYou have a Climb Speed equal to your Speed while you wear this."
                    "\n\n_Quirk._ It hums one low note when a door opens nearby."})
        book = {a["id"]: a for a in data("compendium/equipment.json")["armor"]}["plate-armor"]
        self.assertEqual(plate, {
            "name": "Homeward Plate Armor of Fire Kept Out", "kind": "armor", "category": book["category"], "weight": "65 lb.", "ac": "18",
            "strength": "Str 15", "stealth": "Disadvantage", "base": "Plate Armor", "rarity": "Rare", "costCp": 550000, "attunement": True,
            "magical": True, "made": True, "effects": [{"type": "resistance", "types": ["fire"]}],
            "text": "While you hold or wear it you always know which way is north.\n\nYou have Resistance to Fire damage while you wear or hold this."
                    "\n\n_Quirk._ It hums one low note when a door opens nearby."})
        self.assertEqual(sword, {
            "name": "The Old Promise", "kind": "weapon", "category": "Martial Melee Weapons", "weight": "3 lb.", "damage": "1d8 Slashing",
            "properties": "Versatile (1d10)", "mastery": "Sap", "base": "Longsword", "bonus": 1, "rarity": "Uncommon", "costCp": 41500,
            "attunement": False, "magical": True, "made": True,
            "text": "You have a +1 bonus to attack rolls and damage rolls made with this magic weapon.\n\n_Quirk._ It sulks."})

    def test_armour_asks_what_its_base_asks_and_nothing_where_the_book_has_none(self):
        got = rules("""say(Object.fromEntries(k.basesOf(books.equipment).filter((b) => b.fits !== 'worn')
          .map((b) => { const it = make(b.id, ['glow']); return [b.id, [it.strength ?? null, it.stealth ?? null, 'strength' in it, 'stealth' in it]]; })));""")
        armor = {a["id"]: a for a in data("compendium/equipment.json")["armor"]}
        for base, (strength, stealth, has_strength, has_stealth) in got.items():
            book = armor.get(base, {})
            want = [None if book.get(f, "--") == "--" else book[f] for f in ("strength", "stealth")]
            self.assertEqual([strength, stealth], want, base)
            self.assertEqual([has_strength, has_stealth], [w is not None for w in want], base)
        self.assertEqual((got["plate-armor"][:2], got["padded-armor"][:2]), (["Str 15", "Disadvantage"], [None, "Disadvantage"]))

    def test_each_thing_that_is_wrong_is_said_once_and_in_order(self):
        good = {"base": "ring", "properties": [{"id": "ward-1"}], "quirk": {"id": "hums"}}
        proof = lambda **more: [{"id": "proof", **more}]                                        # noqa: E731
        cases = [
            ({}, []), ({"base": "spoon"}, ["base"]), ({"base": None}, ["base"]), ({"properties": []}, ["none"]), ({"properties": "ward-1"}, ["none"]),
            ({"properties": [{"id": "ward-1"}, {"id": "swim"}, {"id": "hush"}]}, ["many"]),
            ({"properties": [{"id": "ward-9"}]}, ["unknown"]), ({"properties": [None]}, ["unknown"]), ({"properties": ["ward-1"]}, ["unknown"]),
            ({"properties": [{"id": "edge-1"}]}, ["fit"]), ({"base": "shield"}, ["fit"]), ({"base": "spoon", "properties": [{"id": "edge-1"}]}, ["base"]),
            ({"properties": [{"id": "ward-1"}, {"id": "ward-2"}]}, ["twice"]), ({"properties": [{"id": "swim"}, {"id": "swim"}]}, ["twice"]),
            ({"properties": proof()}, ["type"]), ({"properties": proof(type="slashing")}, ["type"]), ({"properties": proof(type="fire")}, []),
            ({"properties": [{"id": "swim", "type": "nonsense"}]}, []),
            ({"quirk": None}, ["quirk"]), ({"quirk": {}}, ["quirk"]), ({"quirk": {"id": "sings"}}, ["quirk"]), ({"quirk": {"id": "sings", "words": "A."}}, ["quirk"]),
            ({"quirk": {"words": " \n\t "}}, ["quirk"]), ({"quirk": {"words": 5}}, ["quirk"]), ({"quirk": {"words": "x" * 201}}, ["quirk"]),
            ({"quirk": {"words": " " + "x" * 200 + " "}}, []), ({"quirk": {"id": None, "words": "It sulks."}}, []), ({"quirk": {"id": "hums", "words": 5}}, []),
            ({"name": 5}, ["name"]), ({"name": "x" * 81}, ["name"]), ({"name": "x" * 80}, []), ({"name": "?!"}, ["name"]),
            ({"name": "   "}, []), ({"name": None}, []), ({"name": ""}, []),
            ({"name": " ring  of PROTECTION"}, ["taken"]), ({"name": "Rope"}, ["taken"]), ({"name": "Longsword"}, ["taken"]), ({"name": "plate-armor"}, ["taken"]),
            ({"base": "spoon", "properties": [{"id": "x"}, {"id": "ward-1"}, {"id": "ward-2"}, {"id": "proof"}], "quirk": 3, "name": "Shield"},
             ["base", "many", "unknown", "twice", "type", "quirk", "taken"]),
        ]
        got = rules(f"""const list = {json.dumps([{**good, **change} for change, _ in cases])};
          say([list.map((r) => k.makeProblems(r, books)), list.map((r) => {{ const x = k.makeItem(r, books); return [x.problems, x.item === null]; }}),
            [null, undefined, 'ring', 7, []].map((r) => k.makeProblems(r, books)), Object.keys(k.PROBLEM_WORDS)]);""")
        for (change, want), said, (again, nothing) in zip(cases, got[0], got[1]):
            with self.subTest(change):
                self.assertEqual(said, want)
                self.assertEqual((again, nothing), (want, bool(want)))
        self.assertEqual(got[2], [["base", "none", "quirk"]] * 5)
        self.assertEqual(got[3], ["base", "none", "many", "unknown", "fit", "twice", "type", "quirk", "name", "taken"])

    def test_a_name_of_the_dms_own_things_may_be_used(self):
        got = rules("""const recipe = { base: 'ring', properties: [{ id: 'swim' }], quirk, name: 'Moon Sash' };
          const { custom, ...printed } = own;
          say([k.makeProblems(recipe, { ...books, items: [...books.items, own] }), k.makeProblems(recipe, { ...books, items: [...books.items, printed] })]);""")
        self.assertEqual(got, [[], ["taken"]])

    def test_a_recipe_half_filled_in_has_a_name_so_far(self):
        got = rules("""say([{}, null, { base: 'ring' }, { properties: [{ id: 'swim' }] }, { base: 'ring', properties: [{ id: 'proof' }, { id: 'swim' }] },
          { base: 'ring', properties: [{ id: 'nothing' }] }].map((r) => [k.madeName(r, books), k.pointsOf(r), k.rarityFor(k.pointsOf(r))]));""")
        self.assertEqual(got, [["", 0, None], ["", 0, None], ["Ring", 0, None], ["Otterquick", 2, "Uncommon"],
                               ["Otterquick Ring", 6, "Rare"], ["Ring", 0, None]])

    def test_two_of_one_recipe_share_nothing(self):
        got = rules("""const a = make('ring', ['ward-1', { id: 'proof', type: 'cold' }]); a.effects[0].value = 9; a.effects[1].types.push('fire');
          say(make('ring', ['ward-1', { id: 'proof', type: 'cold' }]).effects);""")
        self.assertEqual(got, [{"type": "ac_bonus", "value": 1, "needsArmor": False}, {"type": "resistance", "types": ["cold"]}])

    def test_the_price_of_a_rarity_nobody_knows_is_none(self):
        self.assertEqual(rules("say([s.madePrice('Very Rare', 1500), s.madePrice('Common'), s.madePrice('Artifact'), s.madePrice()])"),
                         [4001500, 10000, None, None])

    def test_with_its_list_lost_the_rest_still_works(self):
        got = ask("""
          const whole = globalThis.fetch;
          globalThis.fetch = async (u) => (String(u).endsWith('made-items.json') ? { ok: false, status: 404, json: async () => ({}) } : whole(u));
          const k = await import(app + 'modes/shop/making.js');
          const books = { equipment: await read('compendium/equipment.json'), items: [] };
          const recipe = { base: 'club', properties: [{ id: 'glow' }], quirk: { id: 'hums' } };
          console.log(JSON.stringify([k.MAKING, k.basesOf(books.equipment).length, k.makeProblems(recipe, books), k.rollRecipe({ seed: 1 }, books), k.basesOf(null).length]));""")
        self.assertEqual(got, [{}, 51, ["unknown", "quirk"], None, 0])


@unittest.skipUnless(NODE, "node is not installed")
class RollOne(unittest.TestCase):

    def test_it_gives_what_is_asked_or_nothing(self):
        got = rules("""
          const bases = Object.fromEntries(k.basesOf(books.equipment).map((b) => [b.id, b.fits]));
          const out = [];
          for (const fits of ['weapon', 'armor', 'shield', 'worn', null]) for (const rarity of ['Common', 'Uncommon', 'Rare', 'Very Rare', 'Legendary', null]) {
            for (let seed = 1; seed <= 40; seed += 1) {
              const asked = { seed, fits, rarity }; const r = k.rollRecipe(asked, books);
              const { item, problems } = r ? k.makeItem(r, books) : {};
              out.push([fits, rarity, r && { fits: bases[r.base], rarity: item?.rarity, problems, keys: Object.keys(r), quirk: Object.keys(r.quirk) },
                JSON.stringify(k.rollRecipe(asked, books)) === JSON.stringify(r)]);
            }
          }
          say(out);""")
        for fits, kind, recipe, same in got:
            self.assertTrue(same)
            if kind == "Legendary" and fits in ("weapon", "shield"):
                self.assertIsNone(recipe)
                continue
            self.assertEqual((recipe["problems"], recipe["keys"], recipe["quirk"]), ([], ["base", "properties", "quirk"], ["id"]))
            self.assertEqual((recipe["fits"], recipe["rarity"]), (fits or recipe["fits"], kind or recipe["rarity"]))
        free = [r for fits, kind, r, _ in got if fits is None and kind is None]
        self.assertEqual({r["fits"] for r in free}, set(KINDS.values()), "any kind of thing may come")

    def test_other_seeds_give_other_things(self):
        got = rules("""say([...Array(12).keys()].map((i) => k.rollRecipe({ seed: i + 1, fits: null, rarity: null }, books)));""")
        self.assertGreaterEqual(len({json.dumps(r) for r in got}), 8)
        self.assertGreaterEqual(len({json.dumps([r["base"], r["properties"]]) for r in got}), 8, "and not by the quirk alone")

    def test_what_cannot_be_is_null_and_it_comes_back_at_once(self):
        self.assertEqual(rules("""say([k.rollRecipe({ seed: 1, rarity: 'Artifact' }, books), k.rollRecipe({ seed: 1, fits: 'spoon' }, books),
          k.rollRecipe({ seed: 1, fits: 'weapon' }, {}), typeof k.rollRecipe(undefined, books)])"""), [None, None, None, "object"])


@unittest.skipUnless(NODE, "node is not installed")
class WornOnAHero(unittest.TestCase):

    def test_it_does_what_it_says_when_it_counts(self):
        got = rules("""
          const { derive } = await import(app + 'core/derive.js');
          const sources = { classes: await read('compendium/classes.json'), species: await read('compendium/species.json'),
            equipment: books.equipment, srdEffects: await read('srd-effects.json') };
          const see = (list) => { const d = derive({ id: 'h', name: 'H', species: 'human', classes: [{ class: 'fighter', subclass: null, level: 5 }],
            abilities: { str: 14, dex: 12, con: 12, int: 10, wis: 10, cha: 10 },
            inventory: list.map((x, i) => ({ ...s.carry(x.item), id: `p${i}`, equipped: true, attuned: true, ...x.more })) }, sources);
            const swing = d.attacks.find((a) => /Longsword/.test(a.name));
            return [d.ac, d.abilities.str, d.saves.wis.mod, d.resistances || [], swing ? [swing.attackBonus, swing.damageBonus] : null]; };
          const it = (item, more) => ({ item, more });
          const ring = make('ring', ['ward-1', 'might-19']); const sword = make('longsword', ['edge-2', 'quick']);
          say([see([]), see([it(ring)]), see([it(ring, { attuned: false })]), see([it(ring, { equipped: false })]),
            see([it(make('chain-shirt', ['plate-1', { id: 'proof', type: 'cold' }])), it(make('shield', ['boss-1']), { attuned: false })]),
            see([it(sword)]), see([it(sword, { attuned: false })])]);""")
        bare, ring, unattuned, off, armour, sword, loose = got
        self.assertEqual(bare, [11, 14, 0, [], None])
        self.assertEqual(ring[:2], [12, 19])
        self.assertEqual((unattuned, off), (bare, bare))
        self.assertEqual(armour[0], 13 + 1 + 1 + 2 + 1)
        self.assertEqual([str(r).lower() for r in armour[3]], ["cold"])
        self.assertEqual((sword[4], loose[4]), ([2 + 3 + 2, 2 + 2], [2 + 3, 2]))


@unittest.skipUnless(NODE, "node is not installed")
class OnAShelf(unittest.TestCase):

    def test_a_made_thing_is_bought_as_it_was_made(self):
        for case in ("make('plate-armor', ['plate-1', { id: 'proof', type: 'fire' }])", "make('ring', ['ward-1'])", "make('longsword', ['edge-1'])",
                     "make('shield', ['north'])"):
            with self.subTest(case):
                item, row, bought, less = rules(f"""const it = {case}; const row = shelve(it, {{ priceCp: it.costCp + 5, qty: 2 }});
                  say([it, row, s.carry(row, row.priceCp), s.carry(row, 7)]);""")
                self.assertRegex(row["key"], r"^[0-9a-z]{1,8}-thing$")
                self.assertEqual({k: v for k, v in row.items() if k not in ("key", "qty", "priceCp")}, item)
                pack = {**item, "id": bought["id"], "qty": 1, "equipped": False, "costCp": item["costCp"] + 5}
                self.assertEqual(bought, pack)
                self.assertEqual({**less, "id": 0}, {**pack, "id": 0, "costCp": 7, "listCp": item["costCp"]})

    def test_a_dms_own_thing_keeps_its_words_and_rules_from_a_shelf(self):
        """R114, on a row as it is written now and on one 3.8 kept."""
        now, old, printed, plain = rules("""
          const old = { key: '3-moon-sash', name: 'Moon Sash', kind: 'magic', rarity: 'Rare', attunement: false, costCp: 400000, qty: 1, priceCp: 460000,
            text: own.text, effects: own.effects };
          const cloak = books.items.find((i) => i.id === 'cloak-of-protection');
          say([s.carry(shelve(own)), s.carry(old), s.carry(shelve({ ...cloak, kind: 'magic' })), s.carry({ ...own, custom: false })]);""")
        for bought in (now, old):
            self.assertEqual((bought["text"], bought["effects"]), ("It is always night in it.", [{"type": "ac_bonus", "value": 1, "needsArmor": False}]))
            self.assertEqual({"custom", "key", "priceCp"} & set(bought), set())
        for bought in (printed, plain):
            self.assertEqual({"text", "effects", "custom"} & set(bought), set(), "the book's words stay in the book")

    def test_no_veil_goes_onto_a_shelf_or_into_a_pack(self):
        self.assertEqual(rules("""const it = { ...make('ring', ['swim']), veil: 'u-0123456789abcdef' };
          say(['veil' in shelve(it), 'veil' in s.carry(it), 'veil' in s.carry({ ...shelve(it), veil: 'u-1' })])"""), [False, False, False])

    def test_a_flame_tongue_is_still_one_when_it_is_bought(self):
        bought, facts, text = rules("""
          const { describeItem } = await import(app + 'modes/shop/describe.js');
          const entry = books.items.find((i) => i.name === 'Flame Tongue'); const sword = books.equipment.weapons.find((w) => w.id === 'longsword');
          const { id, qty, equipped, ...thing } = magic.forge(entry, { ...sword, kind: 'weapon' }, { bonus: 0 });
          const bought = s.carry(shelve(thing, { priceCp: 5 }), 5); const said = describeItem(bought, books);
          say([bought, said.facts, said.text]);""")
        self.assertEqual({k: bought.get(k) for k in ("name", "magic", "base", "bonus", "magical")},
                         {"name": "Flame Tongue (Longsword)", "magic": "Flame Tongue", "base": "Longsword", "bonus": 0, "magical": True})
        self.assertIn("Fire damage", text)
        self.assertIn("Damage 1d8 Slashing", facts)

    def test_a_made_thing_never_comes_in_again(self):
        made, words, plain, always = rules("""
          const row = (item, key) => ({ ...shelve(item, { priceCp: 100, qty: 3 }), key });
          const rows = [row(make('longsword', ['edge-1']), 'a'), row(make('ring', ['glow']), 'b'), row(make('plate-armor', ['north']), 'c'),
            row({ ...books.equipment.weapons.find((w) => w.id === 'longsword'), kind: 'weapon' }, 'd')];
          const sold = (shop, day) => shop.stock.flatMap((r) => [1, 2, 3].map(() => m.purchaseEvent({ shop, row: r, priceCp: 1 }, { id: 'c', day })));
          const left = (size) => { const shop = { ...draft, size, stock: rows }; return s.standing(shop, sold(shop, 1), null, 365).left; };
          say([['hamlet', 'village', 'town', 'city'].map(left), rows.map((r) => m.comesBack(r)), m.comesBack(rows[3]),
            m.comesBack({ kind: 'magic', rarity: 'Common' })]);""")
        self.assertEqual(made, [{"a": 0, "b": 0, "c": 0, "d": 3}] * 4)
        self.assertEqual(words, ["no", "no", "no", "yes"])
        self.assertEqual((plain, always), ("yes", "yes"))

    def test_priced_again_a_made_thing_is_left_and_a_books_thing_is_found(self):
        rows, before, changed, unknown, ids = rules("""
          const catalog = [...await s.loadCatalog({ unpriced: true }), { ...own, id: 'x', name: 'Watchful Ring', costCp: 5 }];
          const cloak = catalog.find((i) => i.id === 'cloak-of-protection');
          const stock = [make('ring', ['ward-1']), { ...cloak, costCp: 1 }].map((it) => ({ ...shelve(it, { priceCp: 7 }), key: '12345678-thing' }));
          const { shop, changed, unknown } = s.priceAgain({ ...draft, stock }, catalog);
          say([shop.stock.map((r) => [r.name, r.priceCp, r.costCp]), stock[0].costCp, changed, unknown,
            [...catalog, ...books.equipment.gear].filter((i) => i.id === 'thing' || i.replaces === 'thing').length]);""")
        self.assertEqual(rows, [["Watchful Ring", 7, before], ["Cloak of Protection", 40000, 40000]])
        self.assertEqual((changed, unknown, ids), (1, 1, 0))


class WhoReadsIt(unittest.TestCase):

    def test_no_players_screen_loads_the_maker(self):
        app = ROOT / "app"
        for file in app.rglob("*.js"):
            rel = file.relative_to(app).as_posix()
            if rel.startswith(("modes/dm/", "sim/")) or rel in ("modes/shop/making.js", "sw.js"):
                continue
            self.assertNotRegex(file.read_text(encoding="utf-8"), r"making\.js['\"]|made-items\.json['\"]", rel)


class AtTheCounter(Shown):
    """A made thing and a DM's own, bought in the player's Market."""

    TEXT = "You gain a +1 bonus to Armor Class while you wear this.\n\n_Quirk._ Candles lean toward it."
    RING = {"key": "a1b2-thing", "name": "Watchful Ring of the Way Home, long lost and lately found again", "kind": "magic", "base": "Ring",
            "rarity": "Uncommon", "attunement": False, "magical": True, "made": True, "costCp": 40000, "priceCp": 46000, "qty": 1, "text": TEXT,
            "effects": [{"type": "ac_bonus", "value": 1, "needsArmor": False}]}
    SASH = {"key": "3-moon-sash", "name": "Moon Sash", "kind": "magic", "rarity": "Rare", "attunement": False, "costCp": 400000,
            "priceCp": 460000, "qty": 1, "text": "It is always night in it.", "effects": [{"type": "save_bonus", "value": 1}]}

    def setUp(self):
        super().setUp()
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 9000}, "inventory": []})
        self.keep("shops", {**SHOP, "stock": [self.RING, self.SASH]})

    def pack(self):
        return {i["name"]: i for i in self.disk("characters", "kim")["inventory"]}

    def test_what_is_bought_is_the_thing_with_its_words(self):
        page = self.counter()
        for width in (390, 360):
            page.set_viewport_size({"width": width, "height": 800})
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), width)
        pack.ware(page, self.RING["name"]).locator("summary").click()
        self.shows(page, "Candles lean toward it.", f"{pack.OWN} .item-about[open]")
        for row in (self.RING, self.SASH):
            pack.ware(page, row["name"])
            page.click(f"{pack.OWN} button[aria-label^={json.dumps('Buy ' + row['name'])}]")
            self.came(lambda: row["name"] in self.pack(), True)
            page.wait_for_selector(".action-sheet", state="detached")
        for row in (self.RING, self.SASH):
            got = self.pack()[row["name"]]
            self.assertEqual((got["text"], got["effects"], got.get("made"), got.get("base")),
                             (row["text"], row["effects"], row.get("made"), row.get("base")))
            self.assertEqual({"key", "priceCp", "reserve"} & set(got), set())
        # The market's days are counted here, so a plain Uncommon thing would say "It may come back".
        # The counter reads its stock again once the Story has the purchase.
        self.until(page, "() => document.querySelectorAll('.goods-rows .is-gone').length === 2")
        self.shows(page, "There was only the one", ".goods-rows")
        self.assertIn("There was only the one", page.inner_text(".p-ware:has-text('Watchful Ring')"))
        self.assertIn("It may come back", page.inner_text(".p-ware:has-text('Moon Sash')"))
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
