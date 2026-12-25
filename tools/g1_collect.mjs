/**
 * The G1 collector: what foundry-gym/contracts/G1-artifacts.md promises.
 *
 *     GYM_RUN_DIR=<run folder> node tools/g1_collect.mjs
 *
 * It imports the modules a browser loads from app/, calls them on the fixed
 * cases written below, and writes what they answered into the run folder. It
 * holds no rule of the game: a case says what a hero wears, never what that
 * should come to. Nothing is drawn at random, so two runs write the same rows.
 *
 * G1_BREAK=effects|custom|attune|charges|shelf|give breaks one thing on
 * purpose, between the case and the shipped code or between the code and the
 * file, so a lane can be seen to fail. Such a run is never a counted run.
 *
 * A pack, a party and the Story's record of a use or a gift are put together
 * here, as the screens do it: the contract's first amendment lists each one.
 *
 * When a function it needs is not there, or the cases hold less than the
 * contract says, it writes nothing, says why, and ends with an error.
 */

import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const APP = pathToFileURL(`${ROOT}/app/`).href;
const BREAKS = ['effects', 'custom', 'attune', 'charges', 'shelf', 'give'];
const BREAK = process.env.G1_BREAK || null;
const RUN = process.env.GYM_RUN_DIR;

if (BREAK && !BREAKS.includes(BREAK)) {
  console.error(`g1_collect: G1_BREAK is "${BREAK}". It may be one of: ${BREAKS.join(', ')}. Nothing was written.`);
  process.exit(2);
}
if (!RUN) {
  console.error('g1_collect: GYM_RUN_DIR is not set. It names the folder the artifacts go in. Nothing was written.');
  process.exit(2);
}

/* The app reads its own data with fetch(), and node's fetch opens no file. */
const netFetch = globalThis.fetch;
globalThis.fetch = async (url, opts) => {
  const address = String(url?.url || url);
  if (!address.startsWith('file:')) return netFetch(url, opts);
  try {
    const text = await readFile(fileURLToPath(address), 'utf8');
    return { ok: true, status: 200, json: async () => JSON.parse(text), text: async () => text };
  } catch {
    return { ok: false, status: 404, json: async () => { throw new Error('not found'); }, text: async () => '' };
  }
};

const started = new Date().toISOString();
const json = async (rel) => JSON.parse(await readFile(path.join(ROOT, rel), 'utf8'));
const load = async (rel) => {
  try { return await import(APP + rel); } catch (err) { return { _error: `${rel}: ${err.message}` }; }
};
/** The functions an artifact needs, or the words for why it cannot be written. */
const lacking = (mod, names) => (mod._error ? mod._error
  : names.filter((n) => typeof mod[n] !== 'function').map((n) => `${n}() is not exported`).join('; ') || null);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const copy = (x) => JSON.parse(JSON.stringify(x));
const num = (prefix, n) => `${prefix}${String(n + 1).padStart(3, '0')}`;
const ABILITIES = ['str', 'dex', 'con', 'int', 'wis', 'cha'];

const [classes, species, backgrounds, feats, equipment, magicItems, srdEffects, tables] = await Promise.all([
  json('app/data/compendium/classes.json'), json('app/data/compendium/species.json'),
  json('app/data/compendium/backgrounds.json'), json('app/data/compendium/feats.json'),
  json('app/data/compendium/equipment.json'), json('app/data/compendium/magic-items.json'),
  json('app/data/srd-effects.json'), json('app/data/dm-tables.json'),
]);
const sources = { classes, species, backgrounds, feats, equipment, srdEffects, homebrew: [] };
const book = (id) => {
  const hit = magicItems.find((m) => m.id === id);
  if (!hit) throw new Error(`g1_collect: no magic item "${id}" in magic-items.json`);
  return hit;
};
const speciesName = (id) => species.find((s) => s.id === id)?.name || id;

const derive = await load('core/derive.js');
const items = await load('core/items.js');
const party = await load('modes/dm/party.js');
const stock = await load('modes/shop/stock.js');
const loot = await load('modes/dm/loot.js');
const charges = await load('core/charges.js');
const campaignJs = await load('core/campaign.js');
const eventsJs = await load('core/events.js');
const rngJs = await load('core/rng.js');

const files = {};
/** No artifact is written with a hole in it: the run ends here, before anything is on disk. */
const fail = (file, error) => {
  console.error(`g1_collect: ${file} could not be collected: ${error}. Nothing was written.`);
  process.exit(1);
};

/* ------------------------------------------------------------------ */
/* heroes and packs                                                    */
/* ------------------------------------------------------------------ */

const scoresOf = (list) => Object.fromEntries(ABILITIES.map((a, i) => [a, list[i]]));

function heroOf({ cls, level, sp, scores }, id = 'g1-hero', name = 'Hero') {
  return {
    id, name, ruleset: '2024', species: sp, background: null,
    classes: [{ class: cls, subclass: null, level }],
    abilities: Array.isArray(scores) ? scoresOf(scores) : { ...scores },
    abilityMethod: 'manual', inventory: [], currency: { cp: 0, sp: 0, ep: 0, gp: 0, pp: 0 },
    hp: { current: 1, temp: 0 },
  };
}

/** One thing as the market or a hoard puts it in a pack, with an id that is the same each run. */
let packN = 0;
function inPack(entry, more = {}) {
  packN += 1;
  return { ...stock.carry(entry), id: `g1-pack-${packN}`, ...more };
}

const armorEntry = (id) => equipment.armor.find((a) => a.id === id);
function wear(character, armor, shield) {
  const pack = [];
  if (armor) {
    pack.push({ ...inPack({ ...armorEntry(armor.id), kind: 'armor' }), equipped: true,
      ...(armor.bonus ? { bonus: armor.bonus } : {}) });
  }
  if (shield) {
    pack.push({ ...inPack({ ...armorEntry('shield'), kind: 'armor' }), equipped: true,
      ...(shield.bonus ? { bonus: shield.bonus } : {}) });
  }
  return { ...character, inventory: [...character.inventory, ...pack] };
}

/* ------------------------------------------------------------------ */
/* effects.jsonl                                                       */
/* ------------------------------------------------------------------ */

// Heroes: never a Barbarian or a Monk, and a species that moves no score, Armor Class or save.
const H = {
  fighter: { cls: 'fighter', level: 5, sp: 'human', scores: [16, 12, 14, 10, 10, 8], armor: 'chain-mail', shield: 0 },
  paladin: { cls: 'paladin', level: 5, sp: 'dwarf', scores: [15, 10, 14, 8, 12, 16], armor: 'plate-armor' },
  cleric: { cls: 'cleric', level: 3, sp: 'human', scores: [14, 10, 14, 10, 16, 12], armor: 'scale-mail', shield: 0 },
  wizard: { cls: 'wizard', level: 6, sp: 'elf', scores: [8, 14, 14, 17, 12, 10] },
  sorcerer: { cls: 'sorcerer', level: 10, sp: 'human', scores: [8, 14, 16, 10, 10, 18] },
  rogue: { cls: 'rogue', level: 4, sp: 'halfling', scores: [10, 18, 12, 13, 12, 10], armor: 'leather-armor' },
  ranger: { cls: 'ranger', level: 7, sp: 'elf', scores: [12, 16, 14, 10, 14, 8], armor: 'chain-shirt', shield: 1 },
  bard: { cls: 'bard', level: 9, sp: 'human', scores: [8, 14, 12, 12, 10, 18], armor: 'studded-leather-armor' },
  druid: { cls: 'druid', level: 5, sp: 'orc', scores: [10, 12, 14, 12, 16, 8] },
  warlock: { cls: 'warlock', level: 12, sp: 'human', scores: [8, 14, 14, 12, 10, 18], armor: 'leather-armor' },
};
const bare = (h) => ({ ...h, armor: undefined, shield: undefined });
const ANY = ['fighter', 'paladin', 'cleric', 'wizard', 'sorcerer', 'rogue', 'ranger', 'bard', 'druid', 'warlock'];
const ARCANE = ['wizard', 'sorcerer', 'warlock'];      // who may attune to the staff and the robe

const PROMISED = ['cloak-of-protection', 'ring-of-protection', 'ioun-stone-protection', 'scarab-of-protection',
  'bracers-of-defense', 'staff-of-power', 'robe-of-stars', 'luck-blade', 'stone-of-good-luck-luckstone',
  'robe-of-the-archmagi', 'gauntlets-of-ogre-power', 'amulet-of-health', 'headband-of-intellect',
  'belt-of-giant-strength-hill', 'belt-of-giant-strength-frost-or-stone', 'belt-of-giant-strength-fire',
  'belt-of-giant-strength-cloud', 'belt-of-giant-strength-storm', 'ioun-stone-strength', 'ioun-stone-agility',
  'ioun-stone-fortitude', 'ioun-stone-intellect', 'ioun-stone-insight', 'ioun-stone-leadership',
  'belt-of-dwarvenkind'];
const SETS = ['gauntlets-of-ogre-power', 'amulet-of-health', 'headband-of-intellect', 'belt-of-giant-strength-hill',
  'belt-of-giant-strength-frost-or-stone', 'belt-of-giant-strength-fire', 'belt-of-giant-strength-cloud',
  'belt-of-giant-strength-storm'];
// Things whose text moves none of the three numbers.
const PLAIN = ['bag-of-holding', 'rope-of-climbing', 'wand-of-magic-missiles', 'immovable-rod'];

// A worn thing in a case: [item id, 'EA' equipped and attuned | 'E' | 'A' | '-'].
// A thing that asks for no attunement is never attuned to, whatever the case says.
const on = (id) => [id, 'EA'];
// A DM's own item in a case: { custom: name, attune, rules, how }.
const own = (name, rules, how = 'EA', attune = false) => ({ custom: name, rules, how, attune });

function effectCases() {
  const out = [];
  const add = (h, things, change = {}) => out.push({ hero: { ...h, ...change }, things });

  // 1. What a hero has anyway: nothing worn, or only things of no effect.
  for (const who of ['fighter', 'paladin', 'wizard', 'rogue']) add(H[who], []);
  add(H.cleric, [on(PLAIN[0])]);
  add(H.sorcerer, [on(PLAIN[1]), on(PLAIN[2])]);
  add(H.ranger, [[PLAIN[3], 'E']]);
  add(H.bard, [on(PLAIN[0]), [PLAIN[2], '-']]);
  add(H.druid, [[PLAIN[1], 'E']]);

  // 2. Each promised item, worn and attuned, on a hero who may attune to it.
  PROMISED.forEach((id, i) => {
    const arcane = id === 'staff-of-power' || id === 'robe-of-the-archmagi';
    const who = arcane ? ARCANE[i % ARCANE.length] : ANY[i % ANY.length];
    add(H[who], [on(id)]);
  });
  add(bare(H.warlock), [on('robe-of-the-archmagi')]);
  add(bare(H.fighter), [on('bracers-of-defense')]);
  add(H.wizard, [on('bracers-of-defense')]);

  // 3. Two of one named item, both worn.
  add(H.fighter, [on('cloak-of-protection'), on('cloak-of-protection')]);
  add(H.rogue, [on('ring-of-protection'), on('ring-of-protection')]);
  add(H.cleric, [on('gauntlets-of-ogre-power'), on('gauntlets-of-ogre-power')]);
  add(H.wizard, [on('ioun-stone-protection'), on('ioun-stone-protection')]);
  add(H.sorcerer, [on('bracers-of-defense'), on('bracers-of-defense')]);
  add(H.bard, [on('stone-of-good-luck-luckstone'), on('stone-of-good-luck-luckstone')]);
  add(H.druid, [on('ioun-stone-insight'), on('ioun-stone-insight')]);

  // 4. Asks for attunement, equipped, not attuned.
  ['cloak-of-protection', 'ring-of-protection', 'gauntlets-of-ogre-power', 'amulet-of-health',
    'bracers-of-defense', 'belt-of-giant-strength-fire', 'robe-of-stars', 'headband-of-intellect',
  ].forEach((id, i) => add(H[ANY[(i * 3 + 1) % ANY.length]], [[id, 'E']]));
  add(H.paladin, [[`cloak-of-protection`, 'E'], on('ring-of-protection')]);

  // 5. Attuned and not equipped.
  ['cloak-of-protection', 'ring-of-protection', 'gauntlets-of-ogre-power', 'amulet-of-health',
    'headband-of-intellect', 'belt-of-giant-strength-hill', 'bracers-of-defense',
  ].forEach((id, i) => add(H[ANY[(i * 3 + 2) % ANY.length]], [[id, 'A']]));

  // 6. Two or three different counted items.
  add(H.fighter, [on('cloak-of-protection'), on('ring-of-protection')]);
  add(H.wizard, [on('cloak-of-protection'), on('ring-of-protection'), on('bracers-of-defense')]);
  add(H.paladin, [on('gauntlets-of-ogre-power'), on('amulet-of-health')]);
  add(H.cleric, [on('belt-of-giant-strength-fire'), on('ring-of-protection')]);
  add(H.sorcerer, [on('staff-of-power'), on('robe-of-the-archmagi')]);
  add(H.ranger, [on('ioun-stone-strength'), on('gauntlets-of-ogre-power')]);
  add(H.rogue, [on('belt-of-dwarvenkind'), on('amulet-of-health')]);
  add(H.druid, [on('scarab-of-protection'), on('ioun-stone-protection'), on('stone-of-good-luck-luckstone')]);
  add(H.bard, [on('ioun-stone-agility'), on('robe-of-stars'), on('luck-blade')]);
  add(H.warlock, [on('staff-of-power'), on('cloak-of-protection'), [PLAIN[0], 'E']]);

  // 7. An item sets a score the hero already has, or betters.
  add(H.fighter, [on('gauntlets-of-ogre-power')], { scores: [19, 12, 14, 10, 10, 8] });
  add(H.fighter, [on('gauntlets-of-ogre-power')], { scores: [20, 12, 14, 10, 10, 8] });
  add(H.wizard, [on('headband-of-intellect')], { scores: [8, 14, 14, 20, 12, 10] });
  add(H.paladin, [on('amulet-of-health')], { scores: [15, 10, 19, 8, 12, 16] });
  add(H.ranger, [on('ioun-stone-agility')], { scores: [12, 20, 14, 10, 14, 8] });
  add(H.ranger, [on('ioun-stone-agility')], { scores: [12, 19, 14, 10, 14, 8] });

  // 8. A DM's own item, with rules given through the editor's keep step.
  add(H.wizard, [own('Moonlit Sash', [{ type: 'ac_bonus', value: 1, needsArmor: false }])]);
  add(H.fighter, [own('Bulwark Stud', [{ type: 'ac_bonus', value: 2, needsArmor: true }])]);
  add(H.sorcerer, [own('Bulwark Stud', [{ type: 'ac_bonus', value: 2, needsArmor: true }])]);
  add(H.rogue, [own('Lucky Ribbon', [{ type: 'save_bonus', value: 2 }])]);
  add(H.cleric, [own('Circlet of the Cat', [{ type: 'ability_set', ability: 'dex', value: 18 }])]);
  add(H.rogue, [own('Circlet of the Cat', [{ type: 'ability_set', ability: 'dex', value: 18 }])]);
  add(H.bard, [own('Oathbound Torc', [{ type: 'save_bonus', value: 1 }, { type: 'ac_bonus', value: 1, needsArmor: false }],
    'E', true)]);
  add(H.bard, [own('Oathbound Torc', [{ type: 'save_bonus', value: 1 }, { type: 'ac_bonus', value: 1, needsArmor: false }],
    'EA', true)]);
  add(H.druid, [own('Lucky Ribbon', [{ type: 'save_bonus', value: 2 }]), on('cloak-of-protection')]);
  add(H.paladin, [own('Lucky Ribbon', [{ type: 'save_bonus', value: 2 }], '-')]);

  // 9. A score that is both set and raised (the grader's Q1).
  add(H.sorcerer, [on('amulet-of-health'), on('ioun-stone-fortitude')]);
  add(H.wizard, [on('headband-of-intellect'), on('ioun-stone-intellect')]);
  add(H.fighter, [on('ioun-stone-strength'), on('gauntlets-of-ogre-power')], { scores: [18, 12, 14, 10, 10, 8] });
  add(H.cleric, [own('Circlet of the Cat', [{ type: 'ability_set', ability: 'dex', value: 18 }]), on('ioun-stone-agility')]);
  // 10. A bonus that needs armour, with a shield and no body armour (Q2).
  add({ ...H.cleric, armor: undefined }, [own('Bulwark Stud', [{ type: 'ac_bonus', value: 2, needsArmor: true }])]);
  add({ ...H.fighter, armor: undefined }, [own('Bulwark Stud', [{ type: 'ac_bonus', value: 1, needsArmor: true }]),
    on('ring-of-protection')]);
  return out;
}

/** The rows of effects.jsonl whose numbers are not the bare hero's, as the engine has both. */
const moved = new Set();

function effectRows() {
  const need = lacking(derive, ['derive']) || lacking(items, ['wornEffects', 'setItemRules'])
    || lacking(party, ['partyRow']) || lacking(stock, ['carry']);
  if (need) fail('effects.jsonl', need);
  const rows = effectCases().map((c, n) => {
    const h = c.hero;
    const plain = heroOf(h);
    const before = derive.derive(plain, sources);
    const armor = h.armor ? { id: h.armor, bonus: h.armorBonus || 0 } : null;
    const shield = h.shield === undefined ? null : { bonus: h.shield };
    let hero = wear(plain, armor, shield);
    const said = [];
    for (const t of c.things) {
      if (Array.isArray(t)) {
        const [id, how] = t;
        const entry = book(id);
        const attuned = how.includes('A') && Boolean(entry.attunement);
        hero.inventory.push(inPack({ ...entry, kind: 'magic' },
          { equipped: how.includes('E'), ...(attuned ? { attuned: true } : {}) }));
        said.push({ id, name: entry.name, equipped: how.includes('E'), needs_attunement: Boolean(entry.attunement),
          attuned, custom: null });
      } else {
        // As the DM makes one: a record of their own, rules kept by the editor, then carried.
        const record = { id: `custom-${t.custom}`, name: t.custom, kind: 'Wondrous Item', rarity: 'Rare',
          attunement: t.attune, text: 'A thing of the DM\'s own.', custom: true };
        const kept = items.setItemRules(record, t.rules).record;
        const entry = inPack({ ...kept, kind: 'magic' },
          { equipped: t.how.includes('E'), ...(t.how.includes('A') && t.attune ? { attuned: true } : {}) });
        if (BREAK === 'custom') delete entry.effects;
        hero.inventory.push(entry);
        said.push({ id: `custom:${t.custom}`, name: t.custom, equipped: t.how.includes('E'),
          needs_attunement: t.attune, attuned: t.how.includes('A') && t.attune, custom: copy(t.rules) });
      }
    }
    if (BREAK === 'effects') {
      const worn = new Set(hero.inventory.filter((i) => i.kind === 'armor').map((i) => i.id));
      hero = { ...hero, inventory: hero.inventory.map((i) => (worn.has(i.id) ? i : { ...i, equipped: false })) };
    }
    const d = derive.derive(hero, sources);
    const row = party.partyRow(hero, sources);
    const idOf = (w) => said.find((s) => items.itemKey({ name: s.name }) === w.key)?.id;
    const worn = (d.itemEffects || []).filter((w) => idOf(w));
    const unworn = derive.derive(wear(plain, armor, shield), sources);
    if (!same([d.abilities, d.ac, d.saves], [unworn.abilities, unworn.ac, unworn.saves])) moved.add(num('E', n));
    return {
      id: num('E', n),
      hero: { class: h.cls, level: h.level, species: speciesName(h.sp), scores: before.abilities,
        proficiency_bonus: before.proficiencyBonus,
        save_proficiencies: ABILITIES.filter((a) => before.saves[a].proficient) },
      armor: armor ? { id: armor.id, name: armorEntry(armor.id).name, ac: armorEntry(armor.id).ac, bonus: armor.bonus } : null,
      shield: shield ? { id: 'shield', name: armorEntry('shield').name, bonus: shield.bonus } : null,
      items: said,
      derived: {
        scores: d.abilities, ac: d.ac,
        saves: Object.fromEntries(ABILITIES.map((a) => [a, d.saves[a].mod])),
        attuned: d.attuned, attunement_limit: d.attunementLimit,
        counted: worn.filter((w) => w.counted).map(idOf),
        not_counted: worn.filter((w) => !w.counted).map((w) => ({ id: idOf(w), why: w.why })),
      },
      party: { ac: row.ac, saves: row.saves },
    };
  });
  files['effects.jsonl'] = rows;
  return rows;
}

/* ------------------------------------------------------------------ */
/* custom.jsonl                                                        */
/* ------------------------------------------------------------------ */

const AC1 = { type: 'ac_bonus', value: 1, needsArmor: false };
const SAVE2 = { type: 'save_bonus', value: 2 };
const CUSTOM_CASES = [
  // [name, needs attunement, the rules it had, the rules asked for]
  ['Moonlit Sash', false, [], [AC1]],
  ['Bulwark Stud', false, [], [{ type: 'ac_bonus', value: 2, needsArmor: true }]],
  ['Lucky Ribbon', false, [], [SAVE2]],
  ['Circlet of the Cat', true, [], [{ type: 'ability_set', ability: 'dex', value: 18 }]],
  ['Oathbound Torc', true, [], [{ type: 'save_bonus', value: 1 }, AC1]],
  ['Girdle of the Bull', true, [SAVE2], [{ type: 'ability_set', ability: 'str', value: 30 }]],
  ['Warding Band', false, [], [{ type: 'ac_bonus', value: 5, needsArmor: false }]],
  ['Thinking Cap', false, [AC1], [{ type: 'ability_set', ability: 'int', value: 1 }]],
  ['Saint\'s Knuckle', true, [], [{ type: 'save_bonus', value: 5 }]],
  ['Three-fold Charm', false, [], [AC1, SAVE2, { type: 'ability_set', ability: 'cha', value: 20 }]],
  // No word on armour is "needs armour" (Q5), and no rule at all is how the last one is taken off.
  ['Bulwark Stud', false, [], [{ type: 'ac_bonus', value: 1 }]],
  ['Lucky Ribbon', false, [SAVE2], []],
  // And what must not be kept.
  ['Warding Band', false, [], [{ type: 'ac_bonus', value: 0, needsArmor: false }]],
  ['Warding Band', false, [AC1], [{ type: 'ac_bonus', value: 6, needsArmor: false }]],
  ['Lucky Ribbon', false, [], [{ type: 'save_bonus', value: 40 }]],
  ['Lucky Ribbon', false, [SAVE2], [{ type: 'save_bonus', value: 2.5 }]],
  ['Lucky Ribbon', false, [], [{ type: 'save_bonus', value: '2' }]],
  ['Girdle of the Bull', true, [], [{ type: 'ability_set', ability: 'str', value: 40 }]],
  ['Girdle of the Bull', true, [], [{ type: 'ability_set', ability: 'str', value: 0 }]],
  ['Girdle of the Bull', true, [], [{ type: 'ability_set', ability: 'luck', value: 18 }]],
  ['Thinking Cap', false, [], [{ type: 'ability_set', ability: 'int', value: 'nineteen' }]],
  ['Thinking Cap', false, [AC1], [{ type: 'resource', name: 'Sparks', max: 'level', recharge: 'long' }]],
  ['Thinking Cap', false, [], [{ type: 'ac_formula', base: 13, ability: 'dex' }]],
  ['Three-fold Charm', false, [SAVE2], [AC1, { type: 'save_bonus', value: 0 }]],
  ['Three-fold Charm', false, [], [{ type: 'ability_set', ability: 'wis', value: 31 }, AC1]],
  ['Moonlit Sash', false, [], [{ type: 'ac_bonus', value: -1, needsArmor: false }]],
];

function customRows() {
  const need = lacking(items, ['setItemRules']);
  if (need) fail('custom.jsonl', need);
  files['custom.jsonl'] = CUSTOM_CASES.map(([name, attune, had, asked], n) => {
    const record = { id: `custom-${name}`, name, kind: 'Wondrous Item', rarity: 'Rare', attunement: attune,
      custom: true, ...(had.length ? { effects: copy(had) } : {}) };
    const answer = items.setItemRules(record, copy(asked));
    const accepted = BREAK === 'custom' ? true : answer.problems.length === 0;
    return {
      id: num('C', n),
      item: { name, needs_attunement: attune, rules: copy(had) },
      asked: copy(asked),
      accepted,
      problems: BREAK === 'custom' ? [] : answer.problems,
      kept: BREAK === 'custom' ? copy(asked) : copy(answer.record.effects || []),
      offered: [...(items.ITEM_RULE_KINDS || [])],
    };
  });
  return null;
}

/* ------------------------------------------------------------------ */
/* attune.jsonl                                                        */
/* ------------------------------------------------------------------ */

const A = (cls, level, sp) => ({ cls, level, sp, scores: [13, 13, 13, 13, 13, 13] });
const WHO = {
  barbarian: A('barbarian', 5, 'orc'), bard: A('bard', 5, 'human'), cleric: A('cleric', 5, 'human'),
  druid: A('druid', 5, 'elf'), fighter: A('fighter', 5, 'human'), monk: A('monk', 5, 'halfling'),
  paladin: A('paladin', 5, 'human'), ranger: A('ranger', 5, 'elf'), rogue: A('rogue', 5, 'halfling'),
  sorcerer: A('sorcerer', 5, 'human'), warlock: A('warlock', 5, 'human'), wizard: A('wizard', 5, 'gnome'),
  dwarf: A('fighter', 5, 'dwarf'),
};
const THREE = ['cloak-of-protection', 'ring-of-protection', 'amulet-of-health'];

function attuneCases() {
  const out = [];
  const noted = magicItems.filter((m) => m.attunement && m.attunementNote);
  const ask = (who, id, before = []) => out.push({ hero: WHO[who], id, before });
  const casters = ['bard', 'cleric', 'druid', 'paladin', 'ranger', 'sorcerer', 'warlock', 'wizard'];
  const others = ['fighter', 'rogue', 'barbarian', 'monk'];
  noted.forEach((m, i) => {
    const note = m.attunementNote;
    if (/dwarf/i.test(note)) {
      ask('dwarf', m.id);
      ask('fighter', m.id, ['belt-of-dwarvenkind']);
      ask('fighter', m.id);
      ask('wizard', m.id, ['cloak-of-protection']);
    } else if (/spellcaster/i.test(note)) {
      ask(casters[i % casters.length], m.id);
      ask(others[i % others.length], m.id);
    } else {
      const may = Object.keys(WHO).filter((w) => w !== 'dwarf' && new RegExp(`\\b${w}\\b`, 'i').test(note));
      const mayNot = Object.keys(WHO).filter((w) => w !== 'dwarf' && !may.includes(w));
      ask(may[i % may.length], m.id);
      ask(mayNot[i % mayNot.length], m.id);
      // The limit is asked after who may: full and not of the class is still about the class.
      if (i % 5 === 0) ask(mayNot[(i + 3) % mayNot.length], m.id, THREE);
    }
  });
  // Full: three already, and a fourth that anyone may attune to.
  ask('fighter', 'gauntlets-of-ogre-power', THREE);
  ask('wizard', 'headband-of-intellect', THREE);
  ask('paladin', 'holy-avenger', THREE);
  ask('cleric', 'belt-of-dwarvenkind', ['cloak-of-protection', 'ring-of-protection']);
  // No note: anyone, while there is room.
  ask('rogue', 'cloak-of-protection');
  ask('monk', 'ring-of-protection', ['cloak-of-protection']);
  // A thing that asks for no attunement.
  ask('fighter', 'bag-of-holding');
  ask('wizard', 'wand-of-magic-missiles', THREE);
  return out;
}

function attuneRows() {
  const need = lacking(derive, ['derive']) || lacking(items, ['canAttune']) || lacking(stock, ['carry']);
  if (need) fail('attune.jsonl', need);
  files['attune.jsonl'] = attuneCases().map((c, n) => {
    const entry = book(c.id);
    const hero = heroOf(c.hero);
    for (const id of c.before) {
      hero.inventory.push(inPack({ ...book(id), kind: 'magic' }, { equipped: true, attuned: true }));
    }
    const thing = inPack({ ...entry, kind: 'magic' });
    hero.inventory.push(thing);
    const d = derive.derive(hero, sources);
    // As the sheet asks: the note out of the book, then the hero as the engine reads them.
    const said = items.canAttune(hero, thing, d, entry.attunementNote || '');
    const ok = BREAK === 'attune' ? true : Boolean(said.ok);
    if (ok) thing.attuned = true;
    return {
      id: num('A', n),
      hero: { class: c.hero.cls, level: c.hero.level, species: speciesName(c.hero.sp) },
      attuned_before: c.before.map((id) => ({ id, name: book(id).name })),
      limit: d.attunementLimit,
      item: { id: c.id, name: entry.name, needs_attunement: Boolean(entry.attunement),
        note: entry.attunement ? entry.attunementNote || '' : null },
      answer: ok ? 'accepted' : 'refused',
      reason: BREAK === 'attune' ? 'ok' : said.reason,
      says: ok ? '' : said.says,
      attuned_after: Boolean(thing.attuned),
    };
  });
  return null;
}

/* ------------------------------------------------------------------ */
/* charges.jsonl and potions.jsonl                                     */
/* ------------------------------------------------------------------ */

function chargeRows() {
  const need = lacking(charges, ['chargeSpec', 'chargesNow', 'spend', 'dayOf']) || lacking(stock, ['carry']);
  if (need) fail('charges.jsonl', need);
  // The things the app itself counts, asked of it by the thing as a pack holds it.
  const counted = magicItems.map((entry) => ({ id: entry.id, name: entry.name,
    item: { ...stock.carry({ ...entry, kind: 'magic' }), id: `g1-charged-${entry.id}` } }))
    .filter((x) => charges.chargeSpec(x.item)).sort((a, b) => (a.id < b.id ? -1 : 1));
  files['charges.jsonl'] = counted.map(({ id, name, item: fresh }, n) => {
    const s = charges.chargeSpec(fresh);
    let item = fresh;
    const campaign = { id: 'g1', day: 1 };
    let day = charges.dayOf(campaign, null);
    const { max } = charges.chargesNow(fresh, s, day);
    // What the app read of the text, where nothing means 1. Never asked of spend(): a spend() that
    // refused nothing would then be measured against itself.
    const most = s.most || 1;
    const steps = [];
    const look = () => charges.chargesNow(item, s, day);
    const step = (what) => {
      if (what === 'look') {
        steps.push({ do: 'look', day, accepted: true, roll: null, left: look().left });
      } else if (what === 'dawn') {
        campaign.day += 1;
        day = charges.dayOf(campaign, null);
        const now = look();
        const dawn = (now.dawns || []).find((x) => x.day === day);
        steps.push({ do: 'dawn', day, accepted: true, roll: dawn ? dawn.roll : null, left: now.left });
      } else {
        const r = charges.spend(item, s, day, what);
        // Broken on purpose: the thing is never saved after a use, and the count is read back from it.
        if (r.ok && BREAK !== 'charges') item = r.item;
        const ok = BREAK === 'charges' ? true : Boolean(r.ok);
        steps.push({ do: 'use', spend: what, day, accepted: ok, roll: null, left: look().left });
      }
      return steps[steps.length - 1];
    };
    step('look'); step(1); step(1); step('dawn');
    // Until none are left: no thing here holds more than a few dozen.
    for (let i = 0; i < 200 && look().left > 0 && BREAK !== 'charges'; i += 1) step(1);
    if (BREAK === 'charges') for (let i = 0; i < max; i += 1) step(1);
    step(1);
    step('dawn');
    step(most + 1);
    for (let i = 0; i < 6; i += 1) step('dawn');
    step('look');
    return { id: num('W', n), item: { id, name }, max, regain: String(s.regain),
      when: s.when, most, steps };
  });
  return null;
}

/** An event's type, when the Story knows it. */
const storyType = (type) => (eventsJs.EVENT_TYPES?.[type] ? type : `${type} is unknown to the Story`);

const HEALING = ['potion-of-healing', 'potion-of-healing-greater', 'potion-of-healing-superior',
  'potion-of-healing-supreme'];

// Potions that are drunk and heal nothing: not an oil, which is not drunk, and not
// Potion of Poison, whose text takes hit points away (Q10).
const HEALS_NOTHING = ['elixir-of-health', 'philter-of-love', 'potion-of-climbing', 'potion-of-invisibility',
  'potion-of-water-breathing', 'potion-of-flying'];

function potionRows() {
  const need = lacking(charges, ['drink', 'consumable', 'dayOf']) || lacking(derive, ['derive'])
    || lacking(stock, ['carry']) || lacking(rngJs, ['seededRng']);
  if (need) fail('potions.jsonl', need);
  const cases = [];
  for (const id of HEALING) {
    for (const qty of [1, 2, 5]) for (const short of ['far', 'one']) cases.push({ id, qty, short });
  }
  HEALS_NOTHING.forEach((id, i) => cases.push({ id, qty: [1, 3, 1, 2, 5, 1][i], short: i % 2 ? 'one' : 'far' }));
  files['potions.jsonl'] = cases.map((c, n) => {
    const entry = book(c.id);
    // From a stack, somebody of a high level and nearly down: no roll can fill them, so the roll is what shows.
    const far = c.short === 'far' && c.qty > 1;
    const hero = heroOf(far ? { ...H.fighter, level: 15 } : n % 2 ? H.fighter : H.cleric);
    const maxHp = derive.derive(hero, sources).hp.max;
    hero.hp = { current: c.short === 'one' ? maxHp - 1 : 3, temp: 0 };
    const potion = { ...stock.carry({ ...entry, kind: 'magic' }), id: `g1-potion-${n}`, qty: c.qty };
    const heals = charges.consumable(potion)?.heal || null;
    hero.inventory = [
      { ...stock.carry(equipment.gear.find((g) => g.id === 'rope')), id: `g1-rope-${n}`, qty: 2 },
      potion,
      { ...stock.carry({ ...book('bag-of-holding'), kind: 'magic' }), id: `g1-bag-${n}` },
    ];
    const packOf = (h) => (h.inventory || []).map((i) => ({ name: i.name, qty: i.qty || 1 }));
    const r = charges.drink(hero, potion.id, { rng: rngJs.seededRng(`g1:${c.id}:${n}`, 'drink'), maxHp });
    const after = r.character || hero;
    // The sheet logs this after the save (useUp in app/modes/sheet/use.js, which needs a screen): put together
    // here from what drink() answered, with the same fields. The type is asked of the Story.
    const payload = { item: r.name, itemKey: items.itemKey(potion), day: charges.dayOf(null, hero), usedUp: true, ...(r.roll ? { roll: r.roll, healed: r.healed } : {}) };
    return {
      id: num('P', n),
      potion: { id: c.id, name: entry.name },
      heals: heals ? String(heals).replace(/\s+/g, '') : null,
      hp_before: { current: hero.hp.current, max: maxHp },
      hp_after: { current: after.hp.current, max: derive.derive(after, sources).hp.max },
      pack_before: packOf(hero),
      pack_after: BREAK === 'charges' ? packOf(hero) : packOf(after),
      roll: r.roll || null,
      event: { type: storyType('item_used'), payload },
    };
  });
  return null;
}

/* ------------------------------------------------------------------ */
/* shelf.jsonl                                                         */
/* ------------------------------------------------------------------ */

const shelfOf = (shop) => (shop.stock || []).map((r) => ({ key: r.key, name: r.name, kind: r.kind,
  priceCp: r.priceCp, qty: r.qty, reserve: Boolean(r.reserve) }));

const ADDS = ['Rope', '  longsword ', 'CHAIN MAIL', 'Potion of Healing', 'bag of holding', 'Torch', 'Dagger', 'Shield'];
const NOT_IN_A_BOOK = ['Vorpal Spoon of Nowhere', 'Sack of Wishes', 'Left-handed Anvil'];

function shelfRows(catalog) {
  const need = lacking(stock, ['makeShop', 'editShelf', 'findInCatalog']) || lacking(rngJs, ['seededRng']);
  if (need) fail('shelf.jsonl', need);
  const cases = [];
  for (const type of Object.keys(stock.SHOP_TYPES)) {
    for (const size of Object.keys(stock.SETTLEMENT)) cases.push({ type, size, seed: 11 });
  }
  // More of the small places, where a shelf may be short, and a second draw of the rest.
  for (const type of Object.keys(stock.SHOP_TYPES)) {
    for (const seed of [23, 37]) cases.push({ type, size: 'hamlet', seed });
    cases.push({ type, size: 'village', seed: 41 });
  }
  // A dealer in magic in a hamlet has four things at most: a shelf too short to keep anything back.
  for (const seed of [41, 53, 67]) cases.push({ type: 'arcane', size: 'hamlet', seed });
  const opened = [];
  const rows = cases.map((c, n) => {
    const rng = rngJs.seededRng(`g1:shelf:${c.type}:${c.size}:${c.seed}`, 'shelf');
    const draft = { ...stock.makeShop(catalog, c.type, c.size, { campaignId: 'g1', random: () => rng.float() }),
      id: `g1-shop-${n}` };
    let shop = draft;
    const before = shelfOf(shop);
    const ops = [];
    const edit = (said, op) => {
      // A name no book has never reaches the shelf: the desk says so and stops there.
      const next = op ? stock.editShelf(shop, op) : shop;
      // The same shop back is how the app says no: the DM's screen asks it this way too.
      const accepted = next !== shop;
      const was = shelfOf(shop);
      shop = next;
      ops.push({ ...said, accepted, shelf: BREAK === 'shelf' ? was : shelfOf(shop) });
    };
    const row = (i) => shop.stock[Math.min(i, shop.stock.length - 1)];
    const by = (op, said = op) => edit(said, op);
    let r = row(0);
    by({ op: 'price', key: r.key, priceCp: r.priceCp + 37 + n });
    r = row(1);
    by({ op: 'count', key: r.key, qty: r.qty === 7 ? 8 : 7 });
    by({ op: 'price', key: 'no-such-row', priceCp: 500 });
    by({ op: 'count', key: row(0).key, qty: n % 2 ? 0 : 100 });
    r = row(2);
    by({ op: 'reserve', key: r.key, on: !r.reserve });
    if (n % 3 === 0) by({ op: 'price', key: row(0).key, priceCp: n % 2 ? 0 : 2.5 });
    if (n % 4 === 1) by({ op: 'reserve', key: 'no-such-row', on: true });
    for (const name of [ADDS[n % ADDS.length], NOT_IN_A_BOOK[n % NOT_IN_A_BOOK.length]]) {
      const item = stock.findInCatalog(catalog, name);
      const priceCp = 150 + 25 * n;
      const qty = 1 + (n % 4);
      edit({ op: 'add', name, priceCp, qty }, item ? { op: 'add', item, priceCp, qty } : null);
    }
    by({ op: 'remove', key: row(shop.stock.length - 2).key });
    if (n % 2) by({ op: 'remove', key: 'no-such-row' });
    edit({ op: 'hold_back', on: false }, { op: 'holdBack', on: false });
    if (n % 2 === 0) edit({ op: 'hold_back', on: true }, { op: 'holdBack', on: true });
    // Or one thing kept back by hand after the box is unticked: the last word is a tick on a row.
    else if (n % 4 === 1) by({ op: 'reserve', key: row(n % 3).key, on: true });
    // Opened as the desk opens it: the tick is not part of a kept shop.
    const { holdBack, ...kept } = shop;
    opened.push(kept);
    return { id: num('S', n), shop: c, before, hold_back_before: draft.holdBack,
      ops, after: shelfOf(shop) };
  });
  // What each reader is sent is the server's to say.
  const py = spawnSync('python3', [path.join(ROOT, 'tools', 'g1_collect.py')],
    { input: JSON.stringify(opened), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (py.status !== 0) fail('shelf.jsonl', `tools/g1_collect.py: ${(py.stderr || py.error?.message || '').trim().slice(-300)}`);
  const sent = JSON.parse(py.stdout);
  rows.forEach((r, i) => {
    r.sent = BREAK === 'shelf' ? { ...sent[i], stranger: sent[i].dm } : sent[i];
  });
  files['shelf.jsonl'] = rows;
  return null;
}

/* ------------------------------------------------------------------ */
/* give.jsonl                                                          */
/* ------------------------------------------------------------------ */

// The last two are things the hero they go to has already (Q13).
const NAMED = ['Rope of Climbing', 'Longsword', 'Potion of Healing', 'Cloak of Protection', 'rope', 'bag of holding'];

function giveRows(catalog) {
  const need = lacking(loot, ['rollHoard', 'giveOne', 'giveNamed', 'applyToCharacter'])
    || lacking(stock, ['findInCatalog', 'carry']) || lacking(campaignJs, ['stampDay']);
  if (need) fail('give.jsonl', need);
  const campaign = { id: 'g1', day: 9 };
  const two = (n) => {
    const a = heroOf(H.fighter, 'hero-a', 'Asha');
    const b = heroOf(H.wizard, 'hero-b', 'Bren');
    a.currency = { cp: 4, sp: 3, ep: 0, gp: 20 + n, pp: 1 };
    b.currency = { cp: 0, sp: 9, ep: 1, gp: 5, pp: 0 };
    a.inventory = [{ ...stock.carry(equipment.gear.find((g) => g.id === 'rope')), id: `g1-a-rope-${n}`, qty: 2 }];
    b.inventory = n % 3 ? [{ ...stock.carry({ ...book('bag-of-holding'), kind: 'magic' }), id: `g1-b-bag-${n}` }] : [];
    return [a, b];
  };
  const seen = (h) => ({ id: h.id, name: h.name, pack: (h.inventory || []).map((i) => ({ name: i.name, qty: i.qty || 1 })),
    purse: Object.fromEntries(['cp', 'sp', 'ep', 'gp', 'pp'].map((u) => [u, Number(h.currency?.[u]) || 0])) });
  const hoardSeen = (h) => ({ coins: h.coins.map((c) => ({ unit: c.unit, amount: c.amount })),
    items: h.items.map((i) => ({ id: i.id, name: i.name })),
    valuables: h.valuables.map((v) => ({ name: v.name, gp: v.gp })) });

  // Hoards that hold a thing to give: looked for in a fixed order, so the same ones each run.
  const cases = [];
  const find = (from, want) => {
    let got = 0;
    for (let seed = 1; seed < 400 && got < want; seed += 1) {
      const cr = [3, 8, 14, 20][seed % 4];
      const hoard = loot.rollHoard({ tables, magicItems, cr, seed });
      if (!hoard[from].length) continue;
      cases.push({ from, cr, seed, index: (seed + got) % hoard[from].length });
      got += 1;
    }
  };
  find('items', 16);
  find('valuables', 4);
  NAMED.forEach((name) => cases.push({ from: 'name', name }));

  files['give.jsonl'] = cases.map((c, n) => {
    const heroes = two(n);
    const to = n % 2;
    const before = heroes.map(seen);
    let hoardBefore = null;
    let hoardAfter = null;
    let name = c.name;
    if (c.from === 'name') {
      const entry = stock.findInCatalog(catalog, c.name);
      name = entry.name;
      heroes[to] = BREAK === 'give' ? heroes[to] : loot.giveNamed(heroes[to], entry);
    } else {
      const hoard = loot.rollHoard({ tables, magicItems, cr: c.cr, seed: c.seed });
      hoardBefore = hoardSeen(hoard);
      name = hoard[c.from][c.index].name;
      if (BREAK === 'give') {
        // Broken on purpose: the whole hoard, the old way.
        heroes[to] = loot.applyToCharacter(heroes[to], hoard);
        hoardAfter = hoardSeen({ coins: [], items: [], valuables: [] });
      } else {
        const r = loot.giveOne(hoard, c.from, c.index, heroes[to]);
        heroes[to] = r.character;
        hoardAfter = hoardSeen(r.hoard);
        name = r.given.name;
      }
    }
    return {
      id: num('G', n),
      hoard_before: hoardBefore,
      hoard_after: hoardAfter,
      give: { from: c.from, index: c.from === 'name' ? null : c.index, name, to: heroes[to].id },
      heroes_before: before,
      heroes_after: heroes.map(seen),
      // The desk logs this after the save (handOne in app/modes/dm/panels.js, which needs a screen): put
      // together here with the same fields.
      event: { type: storyType('item_gained'), characterId: heroes[to].id,
        payload: campaignJs.stampDay({ items: [name], given: true }, campaign) },
    };
  });
  return null;
}

/* ------------------------------------------------------------------ */
/* the run                                                             */
/* ------------------------------------------------------------------ */

/** The numbers the contract says a run holds. Fewer is a fault of this file, and it says so. */
function shortOf() {
  const out = [];
  const least = (file, n, what, test) => {
    const have = files[file].filter(test).length;
    if (have < n) out.push(`${file}: ${have} rows ${what}, and the contract says ${n}`);
  };
  const units = (file, pick) => {
    const rows = files[file];
    if (new Set(rows.map((r) => JSON.stringify(pick(r)))).size !== rows.length) out.push(`${file}: two rows are one unit`);
  };
  const all = () => true;
  least('effects.jsonl', 64, 'in all', all);
  least('custom.jsonl', 18, 'in all', all);
  least('attune.jsonl', 44, 'in all', all);
  least('charges.jsonl', 24, 'in all', all);
  least('potions.jsonl', 24, 'in all', all);
  least('shelf.jsonl', 24, 'in all', all);
  least('give.jsonl', 24, 'in all', all);
  units('effects.jsonl', (r) => [r.hero, r.armor, r.shield, r.items]);
  units('custom.jsonl', (r) => [r.item, r.asked]);
  units('attune.jsonl', (r) => [r.hero, r.attuned_before, r.item]);
  units('charges.jsonl', (r) => r.item.id);
  units('potions.jsonl', (r) => [r.potion.id, r.hp_before, r.pack_before]);
  units('shelf.jsonl', (r) => [r.shop, r.ops.map(({ accepted, shelf, ...op }) => op)]);
  units('give.jsonl', (r) => [r.hoard_before, r.give, r.heroes_before]);

  const worn = (i) => i.equipped && (!i.needs_attunement || i.attuned);
  const E = 'effects.jsonl';
  least(E, 8, 'with no item, or only items of no effect', (r) => r.items.every((i) => PLAIN.includes(i.id)));
  least(E, 6, 'with two of one named item, both worn', (r) => r.items.some((i, n) => worn(i)
    && r.items.some((j, m) => m !== n && j.id === i.id && worn(j))));
  least(E, 8, 'equipped and not attuned', (r) => r.items.some((i) => i.needs_attunement && i.equipped && !i.attuned));
  least(E, 6, 'attuned and not equipped', (r) => r.items.some((i) => i.attuned && !i.equipped));
  least(E, 8, 'with no body armour', (r) => !r.armor);
  least(E, 6, 'with a shield', (r) => r.shield);
  least(E, 8, 'with two or three different counted items', (r) => new Set(r.items.filter((i) => worn(i)
    && !PLAIN.includes(i.id)).map((i) => i.id)).size >= 2);
  least(E, 8, 'where an item sets a score', (r) => r.items.some((i) => worn(i) && SETS.includes(i.id)));
  least(E, 6, 'with an item of the DM\'s own', (r) => r.items.some((i) => i.custom));
  for (const id of PROMISED) least(E, 1, `where ${id} is worn`, (r) => r.items.some((i) => i.id === id && worn(i)));
  if (!BREAK) {
    for (const id of PROMISED) least(E, 1, `where ${id} is counted`, (r) => r.derived.counted.includes(id));
    // A setter that counts beside no other item, and the score is what it was: as high already, or higher.
    least(E, 3, 'where an item sets a score that was as high already', (r) => r.items.length === 1
      && SETS.includes(r.derived.counted[0]) && same(r.derived.scores, r.hero.scores));
    // The grader's B1.
    const own = (r) => r.items.some((i) => i.custom);
    least(E, 32, 'of book items that move the numbers', (r) => !own(r) && moved.has(r.id));
    least(E, 4, 'of a DM\'s own item that move the numbers', (r) => own(r) && moved.has(r.id));
  }
  const C = 'custom.jsonl';
  const bonus = (e) => e.type === 'ac_bonus' || e.type === 'save_bonus';
  const asks = (test) => (r) => r.asked.some(test);
  if (!BREAK) {
    least(C, 6, 'kept', (r) => r.accepted);
    least(C, 6, 'refused', (r) => !r.accepted);
  }
  least(C, 1, 'with a value under 1', asks((e) => e.value < 1));
  least(C, 1, 'with a value over the most', asks((e) => e.value > (bonus(e) ? 5 : 30)));
  least(C, 1, 'with a number that is not whole', asks((e) => typeof e.value === 'number' && !Number.isInteger(e.value)));
  least(C, 1, 'with text for a number', asks((e) => typeof e.value === 'string'));
  least(C, 1, 'with an ability that is not one', asks((e) => e.type === 'ability_set' && !ABILITIES.includes(e.ability)));
  least(C, 1, 'with a type no item may have', asks((e) => !items.ITEM_RULE_KINDS.includes(e.type)));
  const P = 'potions.jsonl';
  const short = (r) => r.hp_before.max - r.hp_before.current;
  const stack = (r) => r.pack_before.find((i) => i.name === r.potion.name).qty;
  HEALING.forEach((id, i) => {
    for (const qty of [1, 2, 5]) {
      least(P, 1, `of ${id} from ${qty}, far from full`, (r) => r.potion.id === id && stack(r) === qty && short(r) >= 2);
      least(P, 1, `of ${id} from ${qty}, one short`, (r) => r.potion.id === id && stack(r) === qty && short(r) === 1);
    }
    // The grader's B3: too hurt for any roll to fill.
    least(P, 1, `of ${id} by a hero no roll can fill`, (r) => r.potion.id === id && short(r) >= [10, 20, 40, 60][i]);
  });
  least(P, 4, 'of a potion that heals nothing', (r) => r.heals === null);
  least('shelf.jsonl', 4, 'with fewer than six rows', (r) => r.before.length < 6);
  for (const type of Object.keys(stock.SHOP_TYPES)) least('shelf.jsonl', 1, `of the type ${type}`, (r) => r.shop.type === type);
  for (const size of Object.keys(stock.SETTLEMENT)) least('shelf.jsonl', 1, `of the size ${size}`, (r) => r.shop.size === size);
  const did = (r, op, more = () => true) => r.ops.some((o) => o.op === op && more(o));
  least('shelf.jsonl', files['shelf.jsonl'].length, 'with every kind of edit, a hold_back off and two refused', (r) =>
    ['price', 'count', 'reserve', 'remove', 'add'].every((op) => did(r, op)) && did(r, 'hold_back', (o) => !o.on)
    && r.ops.filter((o) => !o.accepted).length >= 2);
  least('shelf.jsonl', 12, 'opened with a thing kept back', (r) => r.after.some((x) => x.reserve));   // B4
  least('give.jsonl', 12, 'from a hoard of two things or more, with coins', (r) => r.hoard_before          // B5
    && r.hoard_before.items.length + r.hoard_before.valuables.length >= 2 && r.hoard_before.coins.length);
  least('give.jsonl', 16, 'from items', (r) => r.give.from === 'items');
  least('give.jsonl', 4, 'from valuables', (r) => r.give.from === 'valuables');
  least('give.jsonl', 4, 'by name', (r) => r.give.from === 'name');
  if (!BREAK) {
    const At = 'attune.jsonl';
    for (const [why, n] of [['class', 12], ['spellcaster', 4], ['species', 1], ['limit', 3]]) {
      least(At, n, `refused for ${why}`, (r) => r.answer === 'refused' && r.reason === why);
    }
    for (const m of magicItems.filter((x) => x.attunement && x.attunementNote)) {
      least(At, 1, `where ${m.id} is accepted`, (r) => r.item.id === m.id && r.answer === 'accepted');
      least(At, 1, `where ${m.id} is refused to one who may not`, (r) => r.item.id === m.id && r.answer === 'refused'
        && r.reason !== 'limit');
    }
    least(At, 12, 'accepted with a note', (r) => r.answer === 'accepted' && r.item.note);
  }
  return out;
}

async function main() {
  const catalog = typeof stock.loadCatalog === 'function' ? await stock.loadCatalog() : [];
  effectRows();
  customRows();
  attuneRows();
  chargeRows();
  potionRows();
  shelfRows(catalog);
  giveRows(catalog);

  const short = shortOf();
  if (short.length) {
    console.error(`g1_collect: the cases do not hold what the contract says. Nothing was written.\n  ${short.join('\n  ')}`);
    return 1;
  }
  await mkdir(RUN, { recursive: true });
  const names = ['effects.jsonl', 'custom.jsonl', 'attune.jsonl', 'charges.jsonl', 'potions.jsonl',
    'shelf.jsonl', 'give.jsonl'];
  const rows = {};
  for (const name of names) {
    const lines = files[name];
    rows[name] = lines.length;
    await writeFile(path.join(RUN, name), `${lines.map((l) => JSON.stringify(l)).join('\n')}\n`);
  }
  const version = (await readFile(path.join(ROOT, 'VERSION'), 'utf8')).trim();
  await writeFile(path.join(RUN, 'manifest.json'), `${JSON.stringify({
    contract: 'G1', version, break: BREAK, rows, started, finished: new Date().toISOString(),
  }, null, 2)}\n`);
  console.log(`g1_collect: ${names.map((n) => `${n} ${rows[n]}`).join(', ')}${BREAK ? ` (broken on purpose: ${BREAK})` : ''}`);
  return 0;
}

process.exit(await main());
