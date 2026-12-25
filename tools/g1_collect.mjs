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
 * A pack and a party are put together here, as the screens do it: the
 * contract's amendments list each one.
 *
 * WHAT THE APP ANSWERS NEVER STOPS A RUN. A shipped function that throws, or
 * gives nothing, for one case is a row that says so in `app_error`, with null
 * where the answer should stand. The checks at the end count what each case was
 * built to ask (`built`), never what came back, so a fault of the app reaches
 * the grader as wrong rows. Only a function that is not there at all, or fewer
 * cases than the contract says, writes nothing and ends with an error.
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

/* A shelf's keys are drawn at random, so that they tell a player nothing. Here
   the draw is a count, so that two runs write the same rows. No rule reads it. */
let drawn = 0;
Object.defineProperty(globalThis.crypto, 'getRandomValues', { configurable: true,
  value: (into) => { for (let i = 0; i < into.length; i += 1) { drawn += 1; into[i] = Math.imul(drawn, 2654435761) >>> 0; } return into; } });

const started = new Date().toISOString();
const json = async (rel) => JSON.parse(await readFile(path.join(ROOT, rel), 'utf8'));
const load = async (rel) => {
  try { return await import(APP + rel); } catch (err) { return { _error: `${rel}: ${err.message}` }; }
};
/** The functions an artifact needs, or the words for why it cannot be written. */
const lacking = (mod, names) => (mod._error ? mod._error
  : names.filter((n) => typeof mod[n] !== 'function').map((n) => `${n}() is not exported`).join('; ') || null);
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
const eventsJs = await load('core/events.js');
const rngJs = await load('core/rng.js');

const files = {};
/** What each case of a file was built to ask, in the order of its rows. For the checks at the end; never written. */
const built = {};

/** One row's questions to the app: `ask` gives the answer, or `or` when the app threw or gave nothing. */
function asking(before = []) {
  const errors = [...before];
  return {
    say: (words) => { if (!errors.includes(words)) errors.push(words); },
    ask(what, fn, or = null) {
      try {
        const got = fn();
        if (got !== undefined && got !== null) return got;
        this.say(`${what} gave nothing`);
      } catch (err) { this.say(`${what} threw: ${err?.message || err}`); }
      return or;
    },
    error: () => (errors.length ? { app_error: errors.join('; ') } : {}),
  };
}
const noScores = () => Object.fromEntries(ABILITIES.map((a) => [a, null]));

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
function inPack(q, entry, more = {}) {
  packN += 1;
  return { ...q.ask('carry()', () => stock.carry(entry), { name: entry.name, qty: 1 }), id: `g1-pack-${packN}`, ...more };
}

const armorEntry = (id) => equipment.armor.find((a) => a.id === id);
function wear(q, character, armor, shield) {
  const pack = [];
  if (armor) {
    pack.push({ ...inPack(q, { ...armorEntry(armor.id), kind: 'armor' }), equipped: true,
      ...(armor.bonus ? { bonus: armor.bonus } : {}) });
  }
  if (shield) {
    pack.push({ ...inPack(q, { ...armorEntry('shield'), kind: 'armor' }), equipped: true,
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
  // `asks` marks what a case is for, where its things alone do not say it.
  const add = (h, things, change = {}, asks = null) => out.push({ hero: { ...h, ...change }, things, asks });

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
  add(H.fighter, [on('gauntlets-of-ogre-power')], { scores: [19, 12, 14, 10, 10, 8] }, 'high already');
  add(H.fighter, [on('gauntlets-of-ogre-power')], { scores: [20, 12, 14, 10, 10, 8] }, 'high already');
  add(H.wizard, [on('headband-of-intellect')], { scores: [8, 14, 14, 20, 12, 10] }, 'high already');
  add(H.paladin, [on('amulet-of-health')], { scores: [15, 10, 19, 8, 12, 16] }, 'high already');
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
  add(H.sorcerer, [on('amulet-of-health'), on('ioun-stone-fortitude')], {}, 'set and raised');
  add(H.wizard, [on('headband-of-intellect'), on('ioun-stone-intellect')], {}, 'set and raised');
  add(H.fighter, [on('ioun-stone-strength'), on('gauntlets-of-ogre-power')], { scores: [18, 12, 14, 10, 10, 8] },
    'set and raised');
  add(H.cleric, [own('Circlet of the Cat', [{ type: 'ability_set', ability: 'dex', value: 18 }]), on('ioun-stone-agility')],
    {}, 'set and raised');
  // 10. A bonus that needs armour, with a shield and no body armour (Q2).
  add({ ...H.cleric, armor: undefined }, [own('Bulwark Stud', [{ type: 'ac_bonus', value: 2, needsArmor: true }])],
    {}, 'shield alone');
  add({ ...H.fighter, armor: undefined }, [own('Bulwark Stud', [{ type: 'ac_bonus', value: 1, needsArmor: true }]),
    on('ring-of-protection')], {}, 'shield alone');
  return out;
}

function effectRows() {
  const need = lacking(derive, ['derive']) || lacking(items, ['wornEffects', 'setItemRules', 'itemKey'])
    || lacking(party, ['partyRow']) || lacking(stock, ['carry']);
  if (need) fail('effects.jsonl', need);
  const cases = effectCases();
  built['effects.jsonl'] = cases;
  files['effects.jsonl'] = cases.map((c, n) => {
    const q = asking();
    const h = c.hero;
    const plain = heroOf(h);
    const before = q.ask('derive() of the bare hero', () => {
      const d = derive.derive(plain, sources);
      return { proficiency: d.proficiencyBonus, saves: ABILITIES.filter((a) => d.saves[a].proficient) };
    }, { proficiency: null, saves: [] });
    const armor = h.armor ? { id: h.armor, bonus: h.armorBonus || 0 } : null;
    const shield = h.shield === undefined ? null : { bonus: h.shield };
    let hero = wear(q, plain, armor, shield);
    const said = [];
    for (const t of c.things) {
      if (Array.isArray(t)) {
        const [id, how] = t;
        const entry = book(id);
        const attuned = how.includes('A') && Boolean(entry.attunement);
        hero.inventory.push(inPack(q, { ...entry, kind: 'magic' },
          { equipped: how.includes('E'), ...(attuned ? { attuned: true } : {}) }));
        said.push({ id, name: entry.name, equipped: how.includes('E'), needs_attunement: Boolean(entry.attunement),
          attuned, custom: null });
      } else {
        // As the DM makes one: a record of their own, rules kept by the editor, then carried.
        const record = { id: `custom-${t.custom}`, name: t.custom, kind: 'Wondrous Item', rarity: 'Rare',
          attunement: t.attune, text: 'A thing of the DM\'s own.', custom: true };
        const kept = q.ask('setItemRules()', () => items.setItemRules(record, t.rules).record, record);
        const entry = inPack(q, { ...kept, kind: 'magic' },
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
    return {
      id: num('E', n),
      // The scores are the case's own: nothing else on these heroes moves one.
      hero: { class: h.cls, level: h.level, species: speciesName(h.sp), scores: scoresOf(h.scores),
        proficiency_bonus: before.proficiency, save_proficiencies: before.saves },
      armor: armor ? { id: armor.id, name: armorEntry(armor.id).name, ac: armorEntry(armor.id).ac, bonus: armor.bonus } : null,
      shield: shield ? { id: 'shield', name: armorEntry('shield').name, bonus: shield.bonus } : null,
      items: said,
      derived: q.ask('derive()', () => {
        const d = derive.derive(hero, sources);
        const idOf = (w) => said.find((s) => items.itemKey({ name: s.name }) === w.key)?.id;
        const worn = (d.itemEffects || []).filter((w) => idOf(w));
        return {
          scores: d.abilities, ac: d.ac,
          saves: Object.fromEntries(ABILITIES.map((a) => [a, d.saves[a].mod])),
          attuned: d.attuned, attunement_limit: d.attunementLimit,
          counted: worn.filter((w) => w.counted).map(idOf),
          not_counted: worn.filter((w) => !w.counted).map((w) => ({ id: idOf(w), why: w.why })),
        };
      }, { scores: noScores(), ac: null, saves: noScores(), attuned: null, attunement_limit: null, counted: [], not_counted: [] }),
      party: q.ask('partyRow()', () => {
        const { ac, saves } = party.partyRow(hero, sources);
        return { ac, saves };
      }, { ac: null, saves: noScores() }),
      ...q.error(),
    };
  });
}

/* ------------------------------------------------------------------ */
/* custom.jsonl                                                        */
/* ------------------------------------------------------------------ */

const AC1 = { type: 'ac_bonus', value: 1, needsArmor: false };
const SAVE2 = { type: 'save_bonus', value: 2 };
const KEPT_CASES = [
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
];
// And what must not be kept.
const REFUSED_CASES = [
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
  const cases = [...KEPT_CASES.map((c) => ({ c, asks: 'keep' })), ...REFUSED_CASES.map((c) => ({ c, asks: 'refuse' }))];
  built['custom.jsonl'] = cases;
  files['custom.jsonl'] = cases.map(({ c: [name, attune, had, asked] }, n) => {
    const q = asking();
    const record = { id: `custom-${name}`, name, kind: 'Wondrous Item', rarity: 'Rare', attunement: attune,
      custom: true, ...(had.length ? { effects: copy(had) } : {}) };
    const answer = q.ask('setItemRules()', () => {
      const got = items.setItemRules(record, copy(asked));
      return { accepted: got.problems.length === 0, problems: got.problems, kept: copy(got.record.effects || []) };
    }, { accepted: null, problems: [], kept: [] });
    return {
      id: num('C', n),
      item: { name, needs_attunement: attune, rules: copy(had) },
      asked: copy(asked),
      ...(BREAK === 'custom' ? { accepted: true, problems: [], kept: copy(asked) } : answer),
      offered: [...(items.ITEM_RULE_KINDS || [])],
      ...q.error(),
    };
  });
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
  // `want` is the answer the case is built to ask for: counted at the end, and written in no row.
  const ask = (who, id, want, before = []) => out.push({ hero: WHO[who], id, want, before });
  const casters = ['bard', 'cleric', 'druid', 'paladin', 'ranger', 'sorcerer', 'warlock', 'wizard'];
  const others = ['fighter', 'rogue', 'barbarian', 'monk'];
  noted.forEach((m, i) => {
    const note = m.attunementNote;
    if (/dwarf/i.test(note)) {
      ask('dwarf', m.id, 'ok');
      ask('fighter', m.id, 'ok', ['belt-of-dwarvenkind']);
      ask('fighter', m.id, 'species');
      ask('wizard', m.id, 'species', ['cloak-of-protection']);
    } else if (/spellcaster/i.test(note)) {
      ask(casters[i % casters.length], m.id, 'ok');
      ask(others[i % others.length], m.id, 'spellcaster');
    } else {
      const may = Object.keys(WHO).filter((w) => w !== 'dwarf' && new RegExp(`\\b${w}\\b`, 'i').test(note));
      const mayNot = Object.keys(WHO).filter((w) => w !== 'dwarf' && !may.includes(w));
      ask(may[i % may.length], m.id, 'ok');
      ask(mayNot[i % mayNot.length], m.id, 'class');
      // The limit is asked after who may: full and not of the class is still about the class.
      if (i % 5 === 0) ask(mayNot[(i + 3) % mayNot.length], m.id, 'class', THREE);
    }
  });
  // Full: three already, and a fourth that anyone may attune to.
  ask('fighter', 'gauntlets-of-ogre-power', 'limit', THREE);
  ask('wizard', 'headband-of-intellect', 'limit', THREE);
  ask('paladin', 'holy-avenger', 'limit', THREE);
  ask('cleric', 'belt-of-dwarvenkind', 'ok', ['cloak-of-protection', 'ring-of-protection']);
  // No note: anyone, while there is room.
  ask('rogue', 'cloak-of-protection', 'ok');
  ask('monk', 'ring-of-protection', 'ok', ['cloak-of-protection']);
  // A thing that asks for no attunement.
  ask('fighter', 'bag-of-holding', 'no_attunement');
  ask('wizard', 'wand-of-magic-missiles', 'no_attunement', THREE);
  return out;
}

function attuneRows() {
  const need = lacking(derive, ['derive']) || lacking(items, ['canAttune']) || lacking(stock, ['carry']);
  if (need) fail('attune.jsonl', need);
  const cases = attuneCases();
  built['attune.jsonl'] = cases;
  files['attune.jsonl'] = cases.map((c, n) => {
    const q = asking();
    const entry = book(c.id);
    const hero = heroOf(c.hero);
    for (const id of c.before) {
      hero.inventory.push(inPack(q, { ...book(id), kind: 'magic' }, { equipped: true, attuned: true }));
    }
    const thing = inPack(q, { ...entry, kind: 'magic' });
    hero.inventory.push(thing);
    const d = q.ask('derive()', () => derive.derive(hero, sources));
    // As the sheet asks: the note out of the book, then the hero as the engine reads them.
    const said = q.ask('canAttune()', () => {
      const { ok, reason, says } = items.canAttune(hero, thing, d, entry.attunementNote || '');
      return { answer: ok ? 'accepted' : 'refused', reason, says: ok ? '' : says };
    }, { answer: null, reason: null, says: '' });
    if (BREAK === 'attune') Object.assign(said, { answer: 'accepted', reason: 'ok', says: '' });
    if (said.answer === 'accepted') thing.attuned = true;
    return {
      id: num('A', n),
      hero: { class: c.hero.cls, level: c.hero.level, species: speciesName(c.hero.sp) },
      attuned_before: c.before.map((id) => ({ id, name: book(id).name })),
      limit: d?.attunementLimit ?? null,
      item: { id: c.id, name: entry.name, needs_attunement: Boolean(entry.attunement),
        note: entry.attunement ? entry.attunementNote || '' : null },
      ...said,
      attuned_after: Boolean(thing.attuned),
      ...q.error(),
    };
  });
}

/* ------------------------------------------------------------------ */
/* charges.jsonl and potions.jsonl                                     */
/* ------------------------------------------------------------------ */

// The things whose text counts: "has N charges", some back each dawn, and the Robe of Stars, whose six stars
// come back at dusk. Named here and not asked of the app, so one the app has lost is still a row.
const CHARGED = ['cloak-of-invisibility', 'cube-of-force', 'cubic-gate', 'dragon-orb', 'eyes-of-charming',
  'gem-of-seeing', 'hammer-of-thunderbolts', 'helm-of-teleportation', 'mace-of-terror', 'medallion-of-thoughts',
  'pipes-of-haunting', 'pipes-of-the-sewers', 'ring-of-animal-influence', 'ring-of-elemental-command',
  'ring-of-evasion', 'ring-of-shooting-stars', 'ring-of-the-ram', 'robe-of-scintillating-colors', 'robe-of-stars',
  'rod-of-resurrection', 'staff-of-charming', 'staff-of-fire', 'staff-of-frost', 'staff-of-healing',
  'staff-of-power', 'staff-of-striking', 'staff-of-swarming-insects', 'staff-of-the-magi',
  'staff-of-the-woodlands', 'staff-of-withering', 'trident-of-fish-command', 'wand-of-binding',
  'wand-of-enemy-detection', 'wand-of-fear', 'wand-of-fireballs', 'wand-of-lightning-bolts',
  'wand-of-magic-detection', 'wand-of-magic-missiles', 'wand-of-paralysis', 'wand-of-polymorph',
  'wand-of-secrets', 'wand-of-web', 'wand-of-wonder', 'winged-boots'];

function chargeRows() {
  const need = lacking(charges, ['chargeSpec', 'chargesNow', 'spend', 'dayOf', 'recounted']) || lacking(stock, ['carry']);
  if (need) fail('charges.jsonl', need);
  // Those, and anything else the app itself counts: a count it should not have is a row too.
  const more = magicItems.filter((m) => !CHARGED.includes(m.id)
    && asking().ask('chargeSpec()', () => charges.chargeSpec(stock.carry({ ...m, kind: 'magic' })))).map((m) => m.id);
  const cases = [...CHARGED, ...more].sort();
  built['charges.jsonl'] = cases;
  files['charges.jsonl'] = cases.map((id, n) => {
    const q = asking();
    const entry = book(id);
    // As a pack holds it.
    let item = { ...inPack(q, { ...entry, kind: 'magic' }), id: `g1-charged-${id}` };
    const s = q.ask('chargeSpec()', () => charges.chargeSpec(item));
    const campaign = { id: 'g1', day: 1 };
    const today = () => q.ask('dayOf()', () => charges.dayOf(campaign, null));
    let day = today();
    // As the sheet reads a count: put on a day that can go on from here, then counted.
    const held = () => charges.recounted(item, day, campaign.id);
    const look = () => (s ? q.ask('chargesNow()', () => charges.chargesNow(held(), s, day), { left: null, max: null })
      : { left: null, max: null });
    const { max } = look();
    // What the app read of the text, where nothing means 1. Never asked of spend(): a spend() that
    // refused nothing would then be measured against itself.
    const most = s ? s.most || 1 : null;
    const steps = [];
    const step = (what) => {
      if (what === 'look') {
        steps.push({ do: 'look', day, accepted: true, roll: null, left: look().left });
      } else if (what === 'dawn') {
        campaign.day += 1;
        day = today();
        const now = look();
        const dawn = (now.dawns || []).find((x) => x.day === day);
        steps.push({ do: 'dawn', day, accepted: true, roll: dawn ? dawn.roll : null, left: now.left });
      } else {
        const r = s ? q.ask('spend()', () => {
          const got = charges.spend(held(), s, day, what, campaign.id);
          return { ok: Boolean(got.ok), item: got.item };
        }, { ok: null }) : { ok: null };
        // Broken on purpose: the thing is never saved after a use, and the count is read back from it.
        if (r.ok && BREAK !== 'charges') item = r.item;
        steps.push({ do: 'use', spend: what, day, accepted: BREAK === 'charges' ? true : r.ok, roll: null, left: look().left });
      }
    };
    step('look'); step(1); step(1); step('dawn');
    // Until none are left: no thing here holds more than a few dozen.
    for (let i = 0; i < 200 && look().left > 0 && BREAK !== 'charges'; i += 1) step(1);
    if (BREAK === 'charges') for (let i = 0; i < max; i += 1) step(1);
    step(1);
    step('dawn');
    step((most || 1) + 1);
    for (let i = 0; i < 6; i += 1) step('dawn');
    step('look');
    return { id: num('W', n), item: { id, name: entry.name }, max, regain: s ? String(s.regain) : null,
      when: s?.when ?? null, most, steps, ...q.error() };
  });
}

/** An event's type, when the Story knows it. */
const storyType = (type) => (eventsJs.EVENT_TYPES?.[type] ? type : `${type} is unknown to the Story`);
/** The Story's record as the app builds it, or an empty one when the app had none to give. */
const storyEvent = (q, what, build) => q.ask(what, () => {
  const { type, characterId = null, payload } = build();
  return { type: type && storyType(type), characterId, payload: payload || {} };
}, { type: null, characterId: null, payload: {} });

const HEALING = ['potion-of-healing', 'potion-of-healing-greater', 'potion-of-healing-superior',
  'potion-of-healing-supreme'];

// Potions that are drunk and heal nothing: not an oil, which is not drunk, and not
// Potion of Poison, whose text takes hit points away (Q10).
const HEALS_NOTHING = ['elixir-of-health', 'philter-of-love', 'potion-of-climbing', 'potion-of-invisibility',
  'potion-of-water-breathing', 'potion-of-flying'];

function potionRows() {
  const need = lacking(charges, ['drink', 'consumable', 'dayOf', 'itemUsedEvent']) || lacking(derive, ['derive'])
    || lacking(stock, ['carry']) || lacking(rngJs, ['seededRng']);
  if (need) fail('potions.jsonl', need);
  const cases = [];
  for (const id of HEALING) {
    for (const qty of [1, 2, 5]) for (const short of ['far', 'one']) cases.push({ id, qty, short });
  }
  HEALS_NOTHING.forEach((id, i) => cases.push({ id, qty: [1, 3, 1, 2, 5, 1][i], short: i % 2 ? 'one' : 'far' }));
  built['potions.jsonl'] = cases;
  files['potions.jsonl'] = cases.map((c, n) => {
    const q = asking();
    const entry = book(c.id);
    // From a stack, somebody of a high level and nearly down: no roll can fill them, so the roll is what shows.
    c.nearlyDown = c.short === 'far' && c.qty > 1;
    const hero = heroOf(c.nearlyDown ? { ...H.fighter, level: 15 } : n % 2 ? H.fighter : H.cleric);
    const mostHp = (h) => q.ask('derive()', () => derive.derive(h, sources).hp.max);
    const maxHp = mostHp(hero);
    hero.hp = { current: c.short === 'one' ? (maxHp ?? 3) - 1 : 3, temp: 0 };
    const carried = (what, id, more = {}) => ({ ...inPack(q, what), id: `g1-${id}-${n}`, ...more });
    const potion = carried({ ...entry, kind: 'magic' }, 'potion', { qty: c.qty });
    // Null is an answer here: a thing that heals nothing, or that the app does not know as used up.
    const heals = q.ask('consumable()', () => ({ heal: charges.consumable(potion)?.heal || null }), {}).heal;
    hero.inventory = [
      carried(equipment.gear.find((g) => g.id === 'rope'), 'rope', { qty: 2 }),
      potion,
      carried({ ...book('bag-of-holding'), kind: 'magic' }, 'bag'),
    ];
    const packOf = (h) => (h.inventory || []).map((i) => ({ name: i.name, qty: i.qty || 1 }));
    const before = packOf(hero);
    const r = q.ask('drink()', () => {
      const got = charges.drink(hero, potion.id, { rng: rngJs.seededRng(`g1:${c.id}:${n}`, 'drink'), maxHp });
      if (!got.ok) q.say('drink() refused it');
      return got;
    }, { ok: false });
    const after = r.character || hero;
    return {
      id: num('P', n),
      potion: { id: c.id, name: entry.name },
      heals: heals ? String(heals).replace(/\s+/g, '') : null,
      hp_before: { current: hero.hp.current, max: maxHp },
      hp_after: { current: after.hp?.current ?? null, max: mostHp(after) },
      pack_before: before,
      pack_after: BREAK === 'charges' ? before : packOf(after),
      roll: r.roll || null,
      // Asked as the sheet asks it after the save. A drink that was refused is logged by nobody.
      event: storyEvent(q, 'itemUsedEvent()', () => (r.ok
        ? charges.itemUsedEvent(after, potion, charges.dayOf(null, after), r) : { type: null })),
      ...q.error(),
    };
  });
}

/* ------------------------------------------------------------------ */
/* shelf.jsonl                                                         */
/* ------------------------------------------------------------------ */

const shelfOf = (shop) => (shop.stock || []).map((r) => ({ key: r.key, name: r.name, kind: r.kind,
  priceCp: r.priceCp, qty: r.qty, reserve: Boolean(r.reserve) }));

const ADDS = ['Rope', '  longsword ', 'CHAIN MAIL', 'Potion of Healing', 'bag of holding', 'Torch', 'Dagger', 'Shield'];
const SHOPS = ['general', 'smith', 'alchemist', 'arcane'];
const SIZES = ['hamlet', 'village', 'town', 'city'];
const NOT_IN_A_BOOK = ['Vorpal Spoon of Nowhere', 'Sack of Wishes', 'Left-handed Anvil'];

function shelfRows(catalog, lost) {
  const need = lacking(stock, ['makeShop', 'editShelf', 'findInCatalog']) || lacking(rngJs, ['seededRng']);
  if (need) fail('shelf.jsonl', need);
  const cases = [];
  for (const type of SHOPS) {
    for (const size of SIZES) cases.push({ type, size, seed: 11 });
  }
  // More of the small places, where a shelf may be short, and a second draw of the rest.
  for (const type of SHOPS) {
    for (const seed of [23, 37]) cases.push({ type, size: 'hamlet', seed });
    cases.push({ type, size: 'village', seed: 41 });
  }
  // A dealer in magic in a hamlet has four things at most: a shelf too short to keep anything back.
  for (const seed of [41, 53, 67]) cases.push({ type: 'arcane', size: 'hamlet', seed });
  const opened = [];
  const asked = [];
  const rows = cases.map((c, n) => {
    const q = asking(lost);
    q.shop = (what, fn, or) => q.ask(what, () => {
      const got = fn();
      if (!Array.isArray(got?.stock)) throw new Error('no shelf came back');
      return got;
    }, or);
    const rng = rngJs.seededRng(`g1:shelf:${c.type}:${c.size}:${c.seed}`, 'shelf');
    const draft = { ...q.shop('makeShop()', () => stock.makeShop(catalog, c.type, c.size,
      { campaignId: 'g1', random: () => rng.float() }), { stock: [], holdBack: null }), id: `g1-shop-${n}` };
    let shop = draft;
    const before = shelfOf(shop);
    const ops = [];
    let refusable = 0;
    /** One edit. `bad` says the case is built so that it must be refused.
     *  `failed` says the app threw before it could be asked. */
    const edit = (said, op, { bad = false, failed = false } = {}) => {
      if (bad) refusable += 1;
      // A name no book has never reaches the shelf: the desk says so and stops there.
      const next = op ? q.shop('editShelf()', () => stock.editShelf(shop, op)) : shop;
      // The same shop back is how the app says no: the DM's screen asks it this way too.
      const accepted = failed || !next ? null : next !== shop;
      const was = shelfOf(shop);
      shop = next || shop;
      ops.push({ ...said, accepted, shelf: BREAK === 'shelf' ? was : shelfOf(shop) });
    };
    const NO_ROW = { key: 'no-such-row', priceCp: 0, qty: 0, reserve: false };
    const row = (i) => shop.stock[Math.min(i, shop.stock.length - 1)] || NO_ROW;
    const by = (op, bad = false) => edit(op, op, { bad });
    let r = row(0);
    by({ op: 'price', key: r.key, priceCp: r.priceCp + 37 + n });
    r = row(1);
    by({ op: 'count', key: r.key, qty: r.qty === 7 ? 8 : 7 });
    by({ op: 'price', key: 'no-such-row', priceCp: 500 }, true);
    by({ op: 'count', key: row(0).key, qty: n % 2 ? 0 : 100 }, true);
    r = row(2);
    by({ op: 'reserve', key: r.key, on: !r.reserve });
    if (n % 3 === 0) by({ op: 'price', key: row(0).key, priceCp: n % 2 ? 0 : 2.5 }, true);
    if (n % 4 === 1) by({ op: 'reserve', key: 'no-such-row', on: true }, true);
    for (const name of [ADDS[n % ADDS.length], NOT_IN_A_BOOK[n % NOT_IN_A_BOOK.length]]) {
      // Null is an answer here: no book has it.
      const { item } = q.ask('findInCatalog()', () => ({ item: stock.findInCatalog(catalog, name) }), {});
      const priceCp = 150 + 25 * n;
      const qty = 1 + (n % 4);
      edit({ op: 'add', name, priceCp, qty }, item ? { op: 'add', item, priceCp, qty } : null,
        { bad: NOT_IN_A_BOOK.includes(name), failed: item === undefined });
    }
    by({ op: 'remove', key: row(shop.stock.length - 2).key });
    if (n % 2) by({ op: 'remove', key: 'no-such-row' }, true);
    edit({ op: 'hold_back', on: false }, { op: 'holdBack', on: false });
    if (n % 2 === 0) edit({ op: 'hold_back', on: true }, { op: 'holdBack', on: true });
    // Or one thing kept back by hand after the box is unticked: the last word is a tick on a row.
    else if (n % 4 === 1) by({ op: 'reserve', key: row(n % 3).key, on: true });
    // Opened as the desk opens it: the tick is not part of a kept shop.
    const { holdBack, ...kept } = shop;
    opened.push(kept);
    // The last word on `reserve` is a tick, on a shelf long enough to keep something back or on one row by hand.
    const short = c.type === 'arcane' && c.size === 'hamlet';
    asked.push({ ...c, short, refusable, keeps: n % 4 === 1 || (n % 2 === 0 && !short), q });
    return { id: num('S', n), shop: c, before, hold_back_before: draft.holdBack ?? null,
      ops, after: shelfOf(shop) };
  });
  built['shelf.jsonl'] = asked;
  // What each reader is sent is the server's to say.
  const py = spawnSync('python3', [path.join(ROOT, 'tools', 'g1_collect.py')],
    { input: JSON.stringify(opened), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (py.status !== 0) fail('shelf.jsonl', `tools/g1_collect.py: ${(py.stderr || py.error?.message || '').trim().slice(-300)}`);
  const sent = JSON.parse(py.stdout);
  rows.forEach((r, i) => {
    const { error, ...keys } = sent[i];
    if (error) asked[i].q.say(error);
    r.sent = BREAK === 'shelf' ? { ...keys, stranger: keys.dm } : keys;
    Object.assign(r, asked[i].q.error());
  });
  files['shelf.jsonl'] = rows;
}

/* ------------------------------------------------------------------ */
/* give.jsonl                                                          */
/* ------------------------------------------------------------------ */

// The last two are things the hero they go to has already (Q13).
const NAMED = ['Rope of Climbing', 'Longsword', 'Potion of Healing', 'Cloak of Protection', 'rope', 'bag of holding'];

function giveRows(catalog, lost) {
  const need = lacking(loot, ['rollHoard', 'giveOne', 'giveNamed', 'applyToCharacter', 'itemGivenEvent'])
    || lacking(stock, ['findInCatalog', 'carry']);
  if (need) fail('give.jsonl', need);
  const campaign = { id: 'g1', day: 9 };
  const two = (q, n) => {
    const a = heroOf(H.fighter, 'hero-a', 'Asha');
    const b = heroOf(H.wizard, 'hero-b', 'Bren');
    a.currency = { cp: 4, sp: 3, ep: 0, gp: 20 + n, pp: 1 };
    b.currency = { cp: 0, sp: 9, ep: 1, gp: 5, pp: 0 };
    a.inventory = [{ ...inPack(q, equipment.gear.find((g) => g.id === 'rope')), id: `g1-a-rope-${n}`, qty: 2 }];
    b.inventory = n % 3 ? [{ ...inPack(q, { ...book('bag-of-holding'), kind: 'magic' }), id: `g1-b-bag-${n}` }] : [];
    return [a, b];
  };
  const seen = (h) => ({ id: h.id, name: h.name, pack: (h.inventory || []).map((i) => ({ name: i.name, qty: i.qty || 1 })),
    purse: Object.fromEntries(['cp', 'sp', 'ep', 'gp', 'pp'].map((u) => [u, Number(h.currency?.[u]) || 0])) });
  const hoardSeen = (h) => ({ coins: h.coins.map((c) => ({ unit: c.unit, amount: c.amount })),
    items: h.items.map((i) => ({ id: i.id, name: i.name })),
    valuables: h.valuables.map((v) => ({ name: v.name, gp: v.gp })) });

  const NOTHING = { coins: [], items: [], valuables: [] };
  const rolled = (q, { cr, seed }) => q.ask('rollHoard()', () => loot.rollHoard({ tables, magicItems, cr, seed }), NOTHING);
  // Hoards that hold a thing to give: looked for in a fixed order, so the same ones each run. When the app
  // rolls too few that do, the rest are asked for all the same, and their rows say there was nothing.
  const cases = [];
  const find = (from, want) => {
    let got = 0;
    for (let seed = 1; seed < 400 && got < want; seed += 1) {
      const cr = [3, 8, 14, 20][seed % 4];
      const hoard = rolled(asking(), { cr, seed });
      if (!hoard[from]?.length) continue;
      cases.push({ from, cr, seed, index: (seed + got) % hoard[from].length });
      got += 1;
    }
    for (; got < want; got += 1) cases.push({ from, cr: 14, seed: 1000 + got, index: 0 });
  };
  find('items', 16);
  find('valuables', 4);
  NAMED.forEach((name) => cases.push({ from: 'name', name }));

  built['give.jsonl'] = cases;
  files['give.jsonl'] = cases.map((c, n) => {
    const q = asking(c.from === 'name' ? lost : []);
    const heroes = two(q, n);
    const to = n % 2;
    const before = heroes.map(seen);
    let hoardBefore = null;
    let hoardAfter = null;
    let { name } = c;             // the thing asked for
    let given = null;             // the name the app says it gave, which is what the desk logs
    if (c.from === 'name') {
      const entry = q.ask('findInCatalog()', () => stock.findInCatalog(catalog, c.name));
      if (entry) {
        name = entry.name;
        given = entry.name;
        if (BREAK !== 'give') heroes[to] = q.ask('giveNamed()', () => loot.giveNamed(heroes[to], entry), heroes[to]);
      }
    } else {
      const hoard = rolled(q, c);
      hoardBefore = hoardSeen(hoard);
      hoardAfter = hoardBefore;
      name = hoard[c.from][c.index]?.name ?? null;
      if (BREAK === 'give') {
        // Broken on purpose: the whole hoard, the old way.
        heroes[to] = loot.applyToCharacter(heroes[to], hoard);
        hoardAfter = hoardSeen(NOTHING);
        given = name;
      } else {
        const r = q.ask('giveOne()', () => {
          const got = loot.giveOne(hoard, c.from, c.index, heroes[to]);
          return { hero: got.character, seen: seen(got.character), hoard: hoardSeen(got.hoard), name: got.given?.name ?? null };
        });
        if (r) { heroes[to] = r.hero; hoardAfter = r.hoard; given = r.name; }
      }
    }
    if (given === null) q.say('nothing was given');
    return {
      id: num('G', n),
      hoard_before: hoardBefore,
      hoard_after: hoardAfter,
      give: { from: c.from, index: c.from === 'name' ? null : c.index, name, to: before[to].id },
      heroes_before: before,
      heroes_after: heroes.map(seen),
      // Asked as the desk asks it after the save. A gift of nothing is logged by nobody.
      event: storyEvent(q, 'itemGivenEvent()', () => (given === null ? { type: null }
        : loot.itemGivenEvent(before[to].id, [given], campaign))),
      ...q.error(),
    };
  });
}

/* ------------------------------------------------------------------ */
/* the run                                                             */
/* ------------------------------------------------------------------ */

/**
 * The numbers the contract says a run holds, counted over the CASES. Not one of these reads an answer: an app that
 * counts nothing, lets everybody attune or gives nothing away still has every row written, for the grader to judge.
 */
function shortOf() {
  const out = [];
  const least = (file, n, what, test) => {
    const have = built[file].filter(test).length;
    if (have < n) out.push(`${file}: ${have} cases ${what}, and the contract says ${n}`);
  };
  const units = (file, pick = (c) => c) => {
    const cases = built[file];
    if (new Set(cases.map((c) => JSON.stringify(pick(c)))).size !== cases.length) out.push(`${file}: two cases are one unit`);
    if (files[file].length !== cases.length) out.push(`${file}: ${cases.length} cases and ${files[file].length} rows`);
  };
  const E = 'effects.jsonl';
  const C = 'custom.jsonl';
  const At = 'attune.jsonl';
  const P = 'potions.jsonl';
  const S = 'shelf.jsonl';
  const G = 'give.jsonl';
  for (const [file, n] of [[E, 64], [C, 18], [At, 44], ['charges.jsonl', 24], [P, 24], [S, 24], [G, 24]]) {
    least(file, n, 'in all', () => true);
  }
  units(E, (c) => [c.hero, c.things]);
  units(C, (c) => c.c);
  units(At, (c) => [c.hero, c.id, c.before]);
  units('charges.jsonl');
  units(P);
  units(S, (c) => [c.type, c.size, c.seed]);
  units(G);

  // A thing in an effects case, said one way whether it is the book's or the DM's own.
  const things = (c) => c.things.map((t) => {
    const [id, how, asks] = Array.isArray(t) ? [t[0], t[1], book(t[0]).attunement] : [`custom:${t.custom}`, t.how, t.attune];
    return { id, own: !Array.isArray(t), equipped: how.includes('E'), attuned: how.includes('A') && Boolean(asks), asks: Boolean(asks) };
  });
  const worn = (i) => i.equipped && (!i.asks || i.attuned);
  const some = (test) => (c) => things(c).some(test);
  const own = some((i) => i.own);
  least(E, 8, 'with no item, or only items of no effect', (c) => things(c).every((i) => PLAIN.includes(i.id)));
  least(E, 6, 'with two of one named item, both worn', (c) => things(c).some((i, n, all) => worn(i)
    && all.some((j, m) => m !== n && j.id === i.id && worn(j))));
  least(E, 8, 'equipped and not attuned', some((i) => i.asks && i.equipped && !i.attuned));
  least(E, 6, 'attuned and not equipped', some((i) => i.attuned && !i.equipped));
  least(E, 8, 'with no body armour', (c) => !c.hero.armor);
  least(E, 6, 'with a shield', (c) => c.hero.shield !== undefined);
  least(E, 8, 'with two or three different things of effect worn', (c) => new Set(things(c).filter((i) => worn(i)
    && !PLAIN.includes(i.id)).map((i) => i.id)).size >= 2);
  least(E, 8, 'where a thing that sets a score is worn', some((i) => worn(i) && SETS.includes(i.id)));
  least(E, 3, 'where the score it sets was as high already', (c) => c.asks === 'high already');
  least(E, 6, 'with an item of the DM\'s own', own);
  for (const id of PROMISED) least(E, 1, `where ${id} is worn`, some((i) => i.id === id && worn(i)));
  // The grader's B1, B6 and B7. Whether the numbers move is for the grader to work out.
  least(E, 32, 'of book items, one of the 25 worn', (c) => !own(c) && things(c).some((i) => worn(i) && PROMISED.includes(i.id)));
  least(E, 4, 'where an item of the DM\'s own is worn', some((i) => i.own && worn(i)));
  least(E, 3, 'where one score is both set and raised', (c) => c.asks === 'set and raised');
  least(E, 2, 'of a rule that needs armour, with a shield alone', (c) => c.asks === 'shield alone');

  const bonus = (e) => e.type === 'ac_bonus' || e.type === 'save_bonus';
  const asks = (test) => ({ c }) => c[3].some(test);
  least(C, 6, 'to keep', (c) => c.asks === 'keep');
  least(C, 6, 'to refuse', (c) => c.asks === 'refuse');
  least(C, 1, 'with a value under 1', asks((e) => e.value < 1));
  least(C, 1, 'with a value over the most', asks((e) => e.value > (bonus(e) ? 5 : 30)));
  least(C, 1, 'with a number that is not whole', asks((e) => typeof e.value === 'number' && !Number.isInteger(e.value)));
  least(C, 1, 'with text for a number', asks((e) => typeof e.value === 'string'));
  least(C, 1, 'with an ability that is not one', asks((e) => e.type === 'ability_set' && !ABILITIES.includes(e.ability)));
  least(C, 1, 'with a type no item may have', asks((e) => e.type === 'resource' || e.type === 'ac_formula'));

  for (const [why, n] of [['class', 12], ['spellcaster', 4], ['species', 1], ['limit', 3], ['no_attunement', 1]]) {
    least(At, n, `to refuse for ${why}`, (c) => c.want === why);
  }
  const noted = magicItems.filter((x) => x.attunement && x.attunementNote).map((x) => x.id);
  least(At, 12, 'to accept with a note', (c) => c.want === 'ok' && noted.includes(c.id));
  for (const id of noted) {
    least(At, 1, `of ${id} by one who may`, (c) => c.id === id && c.want === 'ok');
    least(At, 1, `of ${id} by one who may not`, (c) => c.id === id && ['class', 'spellcaster', 'species'].includes(c.want));
  }

  for (const id of HEALING) {
    for (const qty of [1, 2, 5]) for (const short of ['far', 'one']) {
      least(P, 1, `of ${id} from ${qty}, ${short}`, (c) => c.id === id && c.qty === qty && c.short === short);
    }
    least(P, 1, `of ${id} by a hero no roll can fill`, (c) => c.id === id && c.nearlyDown);      // B3
  }
  least(P, 4, 'of a potion that heals nothing', (c) => !HEALING.includes(c.id));

  least(S, 4, 'with fewer than six rows', (c) => c.short);
  for (const type of SHOPS) least(S, 1, `of the type ${type}`, (c) => c.type === type);
  for (const size of SIZES) least(S, 1, `of the size ${size}`, (c) => c.size === size);
  least(S, built[S].length, 'with two edits to refuse', (c) => c.refusable >= 2);
  least(S, 12, 'where the last word keeps a thing back', (c) => c.keeps);   // B4
  const every = files[S].filter((r) => ['price', 'count', 'reserve', 'remove', 'add', 'hold_back'].every((op) =>
    r.ops.some((o) => o.op === op && (op !== 'hold_back' || !o.on)))).length;
  if (every < built[S].length) out.push(`${S}: ${every} cases with every kind of edit, and the contract says every one`);

  least(G, 16, 'from items', (c) => c.from === 'items');
  least(G, 4, 'from valuables', (c) => c.from === 'valuables');
  least(G, 4, 'by name', (c) => c.from === 'name');
  return out;
}

async function main() {
  // The books as the shops read them, and as a gift by name does: with the things that have no price.
  const lost = [];
  const read = async (opts) => {
    try { return await stock.loadCatalog(opts); } catch (err) {
      lost.push(`loadCatalog() threw: ${err.message}`);
      return [];
    }
  };
  const catalog = await read();
  const unpriced = await read({ unpriced: true });
  effectRows();
  customRows();
  attuneRows();
  chargeRows();
  potionRows();
  shelfRows(catalog, lost);
  giveRows(unpriced, lost);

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
