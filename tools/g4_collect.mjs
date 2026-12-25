/**
 * The G4 collector: what foundry-gym/contracts/G4-artifacts.md promises, with its amendments.
 *
 *     GYM_RUN_DIR=<run folder> node tools/g4_collect.mjs
 *
 * It imports the modules a browser loads from app/, asks them the fixed cases
 * written below, and writes what the app answered into the run folder. What
 * the server says comes from tools/g4_collect.py, which this starts. It holds
 * no rule of the drawer: a case says what is made, moved or asked for, never
 * what that should come to. No case is drawn at random.
 *
 * G4_BREAK=made|drawer|veil breaks one thing on purpose, between the case and
 * the shipped code or between the code and the file, so a lane can be seen to
 * fail. Such a run is never a counted run.
 *
 * WHAT THE APP ANSWERS NEVER STOPS A RUN. A shipped function that throws, or
 * gives nothing, is a row that says so in `app_error`, with null where the
 * answer should stand. The checks at the end count what each case was built to
 * ask, from what was put in, and never look at an answer. Only a function that
 * is not there, fewer cases than the contract says, or a file that cannot be
 * read or written, writes no manifest and ends with an error.
 */

import { readFile, stat, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const APP = pathToFileURL(`${ROOT}/app/`).href;
const BREAKS = ['made', 'drawer', 'veil'];
const BREAK = process.env.G4_BREAK || null;
const RUN = process.env.GYM_RUN_DIR;

/** The run ends here, before anything is on disk. */
const fail = (what, code = 1) => {
  console.error(`g4_collect: ${what}. Nothing was written.`);
  process.exit(code);
};
if (BREAK && !BREAKS.includes(BREAK)) fail(`G4_BREAK is "${BREAK}". It may be one of: ${BREAKS.join(', ')}`, 2);
if (!RUN || !(await stat(RUN).catch(() => null))?.isDirectory()) fail('GYM_RUN_DIR does not name a folder', 2);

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

/* What the app draws at random is a count here, so that two runs are the same. */
let drawn = 0;
Object.defineProperty(globalThis.crypto, 'getRandomValues', { configurable: true,
  value: (into) => { for (let i = 0; i < into.length; i += 1) { drawn += 1; into[i] = drawn; } return into; } });

const started = new Date().toISOString();
const json = async (rel) => JSON.parse(await readFile(path.join(ROOT, rel), 'utf8'));
const copy = (x) => JSON.parse(JSON.stringify(x));
const num = (prefix, n) => `${prefix}${String(n + 1).padStart(3, '0')}`;

/** A module of the app, with the functions this run asks. One that is not there ends the run. */
async function load(rel, ...names) {
  let mod;
  try { mod = await import(APP + rel); } catch (err) { return fail(`${rel} could not be read: ${err.message}`); }
  const missing = names.filter((n) => typeof mod[n] !== 'function');
  return missing.length ? fail(`${rel} has no ${missing.join('(), ')}()`) : mod;
}
const making = await load('modes/shop/making.js', 'makeItem', 'rollRecipe');
const drawer = await load('modes/dm/drawer.js', 'moveDrawer', 'handTo', 'heldBy', 'sayTo', 'putOnShelf', 'openDraft');
const veil = await load('core/veil.js', 'coverProblems', 'veiledEntry');
const stock = await load('modes/shop/stock.js', 'carry', 'editShelf', 'standing');
const market = await load('modes/shop/market.js', 'purchaseEvent');
const magic = await load('modes/shop/magic.js', 'forge');
const deriveJs = await load('core/derive.js', 'derive');

const inBook = (name) => json(`app/data/compendium/${name}.json`);
const [classes, species, backgrounds, feats, equipment, magicItems, srdEffects, version] = await Promise.all([
  ...['classes', 'species', 'backgrounds', 'feats', 'equipment', 'magic-items'].map(inBook),
  json('app/data/srd-effects.json'), readFile(path.join(ROOT, 'VERSION'), 'utf8'),
]).catch((err) => fail(`a data file cannot be read: ${err.message}`));
const SOURCES = { classes, species, backgrounds, feats, equipment, srdEffects, homebrew: [] };
const BOOKS = { equipment, items: magicItems };

const files = {};
/** The cases of each file, in the order of its rows, for the checks at the end: { asks }. Never written. */
const built = {};

/* ------------------------------------------------------------------ */
/* asking the app                                                      */
/* ------------------------------------------------------------------ */

/** What a function gave. Null can be an answer; nothing at all cannot. */
function given(name, x) {
  if (x === undefined || Number.isNaN(x)) throw new Error(`${name} gave nothing`);
  return x;
}
/** An answer as JSON has it, and never one that JSON would leave out without a word. */
const said = (name, x) => copy(given(name, x));

/** What `fn` answers, or `none` with what was thrown. */
function answered(none, fn) {
  try { return fn(); } catch (err) { return { ...none, app_error: String(err?.message || err) }; }
}
const nothing = (...names) => Object.fromEntries(names.map((n) => [n, null]));

/** One file: its cases, each { asks, ... }, and the row of each. */
function rowsOf(file, prefix, cases, row) {
  built[file] = cases;
  files[file] = cases.map((c, n) => ({ id: num(prefix, n), ...row(c, n) }));
}

/* ------------------------------------------------------------------ */
/* recipes                                                             */
/* ------------------------------------------------------------------ */

const QUIRKS = ['hums', 'cold', 'bread', 'heavy', 'cats', 'letters', 'left', 'tune', 'candle', 'salt', 'names', 'sneeze', 'moths', 'echo', 'knot', 'warm'];
/** "proof:fire" is a property with its type. */
const prop = (text) => { const [id, type] = text.split(':'); return type ? { id, type } : { id }; };
let quirkN = 0;
/** A recipe; the quirks go round, so that every one is asked. */
function recipe(base, properties, more = {}) {
  quirkN += 1;
  return { base, properties: properties.split(' ').filter(Boolean).map(prop), quirk: { id: QUIRKS[quirkN % QUIRKS.length] }, ...more };
}

function madeCases() {
  const out = [];
  // What each case is built to be: the kind of its base and its rarity, or the codes it should meet.
  const sound = (fits, rarity, base, properties, more = {}, ...asks) => out.push({ recipe: recipe(base, properties, more),
    asks: ['sound', fits, rarity, ...(properties.includes(' ') ? ['two'] : []), ...asks] });
  const [C, U, R, V, L] = ['Common', 'Uncommon', 'Rare', 'Very Rare', 'Legendary'];
  const neither = 'asks nothing';
  for (const [rarity, base, p] of [[U, 'longsword', 'edge-1'], [R, 'greataxe', 'edge-2'], [V, 'longbow', 'edge-3'], [U, 'rapier', 'quick'],
    [C, 'quarterstaff', 'glow'], [C, 'dagger', 'clean'], [C, 'spear', 'north']]) sound('weapon', rarity, base, p);
  for (const [rarity, base, p, ...asks] of [[R, 'plate-armor', 'plate-1', 'stealth', 'strength'], [V, 'chain-mail', 'plate-2', 'stealth', 'strength'],
    [L, 'half-plate-armor', 'plate-3', 'stealth'], [L, 'leather-armor', 'plate-3', neither], [R, 'padded-armor', 'proof:acid', 'stealth'],
    [C, 'chain-shirt', 'glow', neither], [C, 'breastplate', 'north', neither]]) sound('armor', rarity, base, p, {}, ...asks);
  for (const [rarity, p] of [[U, 'boss-1'], [R, 'boss-2'], [V, 'boss-3'], [R, 'proof:force'], [U, 'quick'], [C, 'clean']]) sound('shield', rarity, 'shield', p, {}, neither);
  for (const [rarity, base, p] of [[U, 'ring', 'ward-1'], [V, 'cloak', 'ward-2'], [U, 'amulet', 'steady-1'], [V, 'boots', 'steady-2'], [U, 'belt', 'might-19'],
    [R, 'belt', 'might-21'], [V, 'gloves', 'might-23'], [R, 'amulet', 'hale-19'], [U, 'circlet', 'wit-19'], [R, 'bracers', 'proof:thunder'],
    [U, 'gloves', 'climb'], [U, 'boots', 'swim'], [U, 'cloak', 'hush'], [U, 'circlet', 'hawk'], [C, 'ring', 'glow']]) sound('worn', rarity, base, p);
  // Two properties. "crosses": together they come to a rarity that neither has alone.
  const X = 'crosses';
  for (const [fits, rarity, base, p, ...asks] of [['weapon', R, 'longsword', 'edge-1 quick', X], ['weapon', U, 'warhammer', 'glow north', X],
    ['weapon', V, 'greatsword', 'edge-3 clean'], ['weapon', V, 'shortbow', 'quick edge-3'], ['weapon', U, 'club', 'edge-1 clean'],
    ['armor', V, 'plate-armor', 'plate-1 proof:fire', X, 'stealth', 'strength'], ['armor', L, 'splint-armor', 'plate-3 glow', 'stealth', 'strength'],
    ['armor', V, 'scale-mail', 'proof:cold plate-2', 'stealth'], ['armor', U, 'studded-leather-armor', 'clean north', X, neither],
    ['shield', V, 'shield', 'boss-2 proof:radiant', X, neither], ['shield', R, 'shield', 'quick boss-1', X, neither], ['shield', V, 'shield', 'boss-3 quick', neither],
    ['worn', R, 'ring', 'ward-1 climb', X], ['worn', L, 'cloak', 'ward-2 steady-2', X], ['worn', L, 'belt', 'might-23 ward-2', X],
    ['worn', R, 'amulet', 'wit-19 steady-1', X], ['worn', V, 'bracers', 'proof:poison hale-19', X], ['worn', R, 'boots', 'swim hush', X],
    ['worn', U, 'circlet', 'hawk glow'], ['worn', V, 'gloves', 'might-21 hale-19', X]]) sound(fits, rarity, base, p, {}, ...asks);
  // The DM's own name, and the DM's own words for the quirk.
  sound('worn', U, 'ring', 'swim', { name: 'Tollkeeper\'s Band' }, 'own name');
  sound('weapon', U, 'flail', 'edge-1', { name: '  The   Last\tWord ' }, 'own name');
  sound('armor', R, 'ring-mail', 'plate-1', { name: `${'Long '.repeat(15)}Name9` }, 'own name', 'stealth');
  sound('worn', U, 'cloak', 'hush', { name: 'Ring' }, 'own name');
  sound('worn', C, 'belt', 'north', { name: '   ' });
  sound('worn', C, 'amulet', 'clean', { name: null });
  sound('worn', U, 'boots', 'climb', { quirk: { words: 'It squeaks on Tuesdays.' } }, 'own words');
  sound('weapon', C, 'mace', 'glow', { quirk: { words: '  It has a dent shaped like a goose. \n' } }, 'own words');
  sound('shield', U, 'shield', 'boss-1', { quirk: { words: 'x'.repeat(200) } }, 'own words');
  sound('worn', R, 'ring', 'proof:necrotic', { quirk: { words: 'It is cold where a name was filed off.' }, name: 'Widow Marl\'s Ring' }, 'own words', 'own name');
  sound('worn', U, 'ring', 'climb:fire', { quirk: { id: 'salt', words: 'Not these words.' } });

  const wrong = (codes, r) => out.push({ recipe: r, asks: ['wrong', ...codes, ...(codes.length > 1 ? ['many codes'] : [])] });
  wrong(['base'], recipe('spork', 'glow'));
  wrong(['base'], recipe('', 'edge-1'));
  wrong(['base'], recipe('Longsword', 'edge-1'));
  wrong(['none'], recipe('ring', ''));
  wrong(['none'], { ...recipe('longsword', ''), properties: null });
  wrong(['none'], { base: 'shield', quirk: { id: 'cats' } });
  wrong(['many'], recipe('ring', 'ward-1 climb swim'));
  wrong(['many'], recipe('longsword', 'edge-1 glow north'));
  wrong(['unknown'], recipe('ring', 'sharp'));
  wrong(['unknown'], recipe('cloak', 'ward-1 edge-9'));
  wrong(['fit'], recipe('longsword', 'ward-1'));
  wrong(['fit'], recipe('ring', 'edge-1'));
  wrong(['fit'], recipe('shield', 'plate-2'));
  wrong(['fit'], recipe('plate-armor', 'boss-1'));
  wrong(['fit'], recipe('longbow', 'proof:fire'));
  wrong(['twice'], recipe('ring', 'ward-1 ward-2'));
  wrong(['twice'], recipe('longsword', 'edge-3 edge-1'));
  wrong(['twice'], recipe('cloak', 'proof:fire proof:cold'));
  wrong(['type'], recipe('ring', 'proof'));
  wrong(['type'], recipe('shield', 'proof:slashing'));
  wrong(['quirk'], { base: 'ring', properties: [{ id: 'climb' }] });
  wrong(['quirk'], recipe('ring', 'swim', { quirk: null }));
  wrong(['quirk'], recipe('ring', 'swim', { quirk: { id: 'sings' } }));
  wrong(['quirk'], recipe('ring', 'swim', { quirk: { words: '   ' } }));
  wrong(['quirk'], recipe('ring', 'swim', { quirk: { words: 'y'.repeat(201) } }));
  wrong(['name'], recipe('ring', 'hush', { name: '!?! ...' }));
  wrong(['name'], recipe('ring', 'hush', { name: 'n'.repeat(81) }));
  wrong(['taken'], recipe('ring', 'hush', { name: 'Ring of Protection' }));
  wrong(['taken'], recipe('longsword', 'edge-1', { name: ' long-SWORD ' }));
  wrong(['taken'], recipe('cloak', 'hush', { name: 'Rope' }));
  wrong(['base', 'none', 'quirk'], { base: 'moon', properties: [], quirk: {} });
  wrong(['many', 'unknown', 'fit', 'twice'], recipe('ring', 'ward-1 ward-2 edge-1 blade'));
  wrong(['fit', 'twice', 'type'], recipe('longsword', 'proof proof:cold'));
  wrong(['type', 'quirk', 'name'], recipe('ring', 'proof:mud', { quirk: { words: '' }, name: '***' }));
  wrong(['quirk', 'taken'], recipe('ring', 'glow', { quirk: { id: '' }, name: 'Bag of Holding' }));
  return out;
}

/** The recipe on its way to the app. */
const asAsked = (r) => (BREAK === 'made' && Array.isArray(r.properties) ? { ...r, properties: r.properties.slice(0, 1) } : r);

function madeRows() {
  rowsOf('made.jsonl', 'M', madeCases(), (c) => ({ recipe: c.recipe, ...answered(nothing('problems', 'item'), () => {
    const got = given('makeItem()', making.makeItem(copy(asAsked(c.recipe)), BOOKS));
    return { problems: said('makeItem().problems', got.problems), item: said('makeItem().item', got.item) };
  }) }));
}

function rollRows() {
  const RARITY = ['Common', 'Uncommon', 'Rare', 'Very Rare', 'Legendary'];
  const cases = [];
  const ask = (seed, fits, rarity) => cases.push({ asked: { seed, fits, rarity }, asks: [`fits ${fits}`, `rarity ${rarity}`,
    ...(rarity === 'Legendary' && ['weapon', 'shield'].includes(fits) ? ['no answer'] : []), ...(fits === null && rarity === null ? ['listed'] : [])] });
  ['weapon', 'armor', 'shield', 'worn'].forEach((fits, i) => {
    RARITY.forEach((rarity, k) => ask(100 + 10 * i + k, fits, rarity));
    ask(200 + i, fits, null);
  });
  RARITY.forEach((rarity, k) => ask(300 + k, null, rarity));
  ask(410, 'weapon', 'Legendary');
  ask(411, 'shield', 'Legendary');
  for (let seed = 1; seed <= 12; seed += 1) ask(seed, null, null);
  rowsOf('rolls.jsonl', 'R', cases, (c) => ({ asked: c.asked, ...answered(nothing('recipe', 'again'), () => {
    const roll = () => said('rollRecipe()', making.rollRecipe(copy(c.asked), BOOKS));
    return { recipe: roll(), again: roll() };
  }) }));
}

/* ------------------------------------------------------------------ */
/* the records of a drawer                                             */
/* ------------------------------------------------------------------ */

const hex = (n) => (BigInt(n + 1) * 0x9e3779b97f4a7c15n % (1n << 64n)).toString(16).padStart(16, '0');
const recordId = (n) => `mk-${hex(n)}`;
const tokenOf = (n) => `u-${hex(n + 5000)}`;
const AT = '2026-12-01T18:00:00.000Z';

/** A thing as the shipped code makes it. When it makes none, the row that asks says so. */
function thingOf(r) {
  const { item, problems } = making.makeItem(copy(r), BOOKS);
  if (!item) throw new Error(`makeItem() refused a sound recipe: ${problems.join(', ')}`);
  return copy(item);
}
/** A book's thing on a plain weapon or armour, as a pack holds it. */
function forged(name, base) {
  const entry = magicItems.find((m) => m.name === name) || fail(`the book has no ${name}`);
  const list = [...equipment.weapons.map((w) => ({ ...w, kind: 'weapon' })), ...equipment.armor.map((a) => ({ ...a, kind: 'armor' }))];
  const plain = list.find((b) => b.id === base) || fail(`the book has no ${base}`);
  const bonus = { 'Holy Avenger': 3, 'Dragon Scale Mail': 1, 'Dwarven Plate': 2 }[name] || 0;
  return bare(stock.carry(magic.forge(entry, plain, { bonus })));
}
const bare = ({ id, qty, equipped, attuned, charges, note, veil: _, custom, ...thing }) => copy(thing);
const booked = (name) => bare(stock.carry(magicItems.find((m) => m.name === name) || fail(`the book has no ${name}`)));
/** The things that were not made here. */
const OTHERS = {
  flame: () => forged('Flame Tongue', 'longsword'),
  avenger: () => forged('Holy Avenger', 'greatsword'),
  scales: () => forged('Dragon Scale Mail', 'scale-mail'),
  dwarven: () => forged('Dwarven Plate', 'plate-armor'),
  // It says of itself that it hinders nobody: the plain Chain Mail under it does.
  mithral: () => { const { stealth, strength, ...thing } = forged('Mithral Armor', 'chain-mail'); return thing; },
  poison: () => booked('Potion of Poison'),
  cloak: () => booked('Cloak of Protection'),
  sash: () => ({ name: 'Harbour Sash', kind: 'magic', rarity: 'Rare', attunement: false, costCp: 400000, text: 'Woven from old rigging. It keeps a blow away.',
    effects: [{ type: 'ac_bonus', value: 1, needsArmor: false }] }),
  charm: () => ({ name: 'Ferryman\'s Charm', kind: 'magic', rarity: 'Uncommon', attunement: true, text: 'A coin with a hole in it, for the fare back.',
    effects: [{ type: 'save_bonus', value: 1 }] }),
  bell: () => ({ name: 'Drowned Bell', kind: 'magic', rarity: 'Common', costCp: 10000, text: 'It rings under water and nowhere else.' }),
  rope: () => ({ name: 'Rope', kind: 'gear', weight: '5 lb.', costCp: 100 }),
};

/**
 * A record. `what` is a recipe, or the name of one of OTHERS. The states
 * other than waiting have what a move leaves on them.
 */
function record(n, what, state = 'waiting', more = {}) {
  const own = typeof what === 'string';
  const thing = own ? OTHERS[what]() : thingOf(what);
  const out = state === 'veiled' || state === 'known'
    ? { to: 'g4-ann', cover: { name: 'Odd trinket', text: 'Dull, and older than it looks.' }, veil: tokenOf(n), day: 4 }
    : state === 'given' ? { to: 'g4-ann', day: 4 } : state === 'shelf' ? { shopId: 'shop-old', day: 4 } : {};
  return { id: recordId(n), campaignId: 'g4-camp', state, thing, made: own ? null : copy(what), to: null, shopId: null, cover: null, veil: null, day: null,
    createdAt: AT, ...out, ...more };
}
/** The recipes the later files use: one of each kind of base, and of the plain and the dear. */
const RECIPES = {
  sword: recipe('longsword', 'edge-1'),
  bow: recipe('longbow', 'edge-2 glow'),
  staff: recipe('quarterstaff', 'glow'),
  dirk: recipe('dagger', 'quick edge-1', { name: 'Thimble' }),
  plate: recipe('plate-armor', 'plate-1'),
  mail: recipe('chain-mail', 'proof:cold'),
  padded: recipe('padded-armor', 'clean'),
  shirt: recipe('chain-shirt', 'north'),
  leather: recipe('leather-armor', 'plate-2'),
  shield: recipe('shield', 'boss-1'),
  bulwark: recipe('shield', 'quick boss-2'),
  ring: recipe('ring', 'ward-1 climb'),
  cloak: recipe('cloak', 'hush'),
  boots: recipe('boots', 'swim', { name: 'Marsh Walkers' }),
  belt: recipe('belt', 'might-21', { quirk: { words: 'The buckle is a sleeping toad.' } }),
  lamp: recipe('amulet', 'glow'),
  circlet: recipe('circlet', 'wit-19 hawk'),
};
const KIND_OF = { sword: 'weapon', bow: 'weapon', staff: 'weapon', dirk: 'weapon', plate: 'armor', mail: 'armor', padded: 'armor', shirt: 'armor', leather: 'armor',
  shield: 'shield', bulwark: 'shield', ring: 'worn', cloak: 'worn', boots: 'worn', belt: 'worn', lamp: 'worn', circlet: 'worn' };
const COMMON = ['staff', 'padded', 'shirt', 'lamp'];
const whatOf = (name) => RECIPES[name] || name;

/** A row whose record could not even be made says so, with the name of what was asked in its place. */
function withRecord(make, none, work) {
  let record_;
  try { record_ = make(); } catch (err) { return { record: null, ...none, app_error: String(err?.message || err) }; }
  return { record: record_, ...work(record_) };
}

/* ------------------------------------------------------------------ */
/* worn.jsonl                                                          */
/* ------------------------------------------------------------------ */

const ABILITIES = ['str', 'dex', 'con', 'int', 'wis', 'cha'];
const scoresOf = (list) => Object.fromEntries(ABILITIES.map((a, i) => [a, list[i]]));

function wornCases() {
  const out = [];
  const on = (base, p, how = 'EA', more = {}) => ({ recipe: recipe(base, p, more), equipped: how.includes('E'), attuned: how.includes('A') });
  const add = (level, scores, armor, made, ...asks) => out.push({ hero: { level, scores: scoresOf(scores) }, armor, made, asks: [...asks, ...(made.length > 1 ? ['two things'] : [])] });
  const a = [15, 14, 13, 10, 12, 8];
  const b = [8, 17, 14, 11, 10, 13];
  const c = [16, 9, 12, 8, 13, 10];
  const [W, A, S] = ['weapon', 'armor', 'shield'];
  // Weapons: the hand it is swung with, and its bonus.
  add(1, a, null, [on('longsword', 'edge-1', 'E')], W);
  add(5, a, 'chain-shirt', [on('greataxe', 'edge-2', 'E')], W);
  add(9, b, 'leather-armor', [on('rapier', 'edge-3', 'E')], W);
  add(13, b, null, [on('longbow', 'edge-1', 'E')], W);
  add(17, c, 'chain-mail', [on('warhammer', 'edge-1 quick', 'EA')], W);
  add(3, c, null, [on('dagger', 'edge-2 quick', 'EA')], W);
  add(20, a, 'plate-armor', [on('heavy-crossbow', 'edge-3 clean', 'E')], W);
  add(6, b, 'studded-leather-armor', [on('shortsword', 'glow', 'E')], W);
  add(8, a, null, [on('halberd', 'edge-2', 'E'), on('belt', 'might-21', 'EA')], W, 'raises str');
  // Not attuned: it is a sword still, and no better one.
  const no = 'not attuned';
  add(7, a, null, [on('longsword', 'edge-2 quick', 'E')], W, no, 'not attuned, a bonus');
  add(11, b, null, [on('scimitar', 'quick edge-1', 'E')], W, no, 'not attuned, a bonus');
  add(4, a, null, [on('ring', 'ward-1', 'E')], no);
  add(10, a, 'breastplate', [on('amulet', 'hale-19', 'E')], no);
  add(2, c, null, [on('cloak', 'steady-1 swim', 'E')], no);
  add(12, c, null, [on('gloves', 'climb', 'E')], no);
  add(14, a, null, [on('chain-shirt', 'plate-1 proof:fire', 'E')], A, no);
  add(15, a, null, [on('shield', 'boss-2 quick', 'E')], S, no);
  // Attuned, and in the bag.
  const bag = 'not worn';
  add(4, a, null, [on('ring', 'ward-2', 'A')], bag);
  add(16, b, 'leather-armor', [on('belt', 'might-23', 'A')], bag);
  add(18, c, null, [on('bracers', 'proof:cold', 'A')], bag);
  add(19, c, null, [on('circlet', 'wit-19 steady-1', 'A')], bag);
  add(5, b, null, [on('longbow', 'edge-3', '')], 'in the bag');
  // Armour and shields.
  add(5, a, null, [on('plate-armor', 'plate-1', 'E')], A);
  add(8, b, null, [on('leather-armor', 'plate-3', 'E')], A);
  add(12, b, null, [on('scale-mail', 'plate-2', 'E')], A);
  add(16, c, null, [on('chain-mail', 'plate-1 proof:lightning', 'EA')], A, 'resistance');
  add(1, b, null, [on('padded-armor', 'glow', 'E')], A);
  add(1, a, 'leather-armor', [on('shield', 'boss-1', 'E')], S);
  add(6, b, null, [on('shield', 'boss-3', 'E')], S);
  add(10, c, 'splint-armor', [on('shield', 'boss-2 proof:psychic', 'EA')], S, 'resistance');
  add(13, a, 'half-plate-armor', [on('shield', 'north', 'E')], S);
  // What is worn otherwise.
  add(1, a, null, [on('ring', 'ward-1')], 'ac');
  add(5, b, 'studded-leather-armor', [on('cloak', 'ward-2 steady-2')], 'ac', 'save');
  add(9, c, null, [on('boots', 'steady-1 climb')], 'save', 'climb');
  add(13, a, null, [on('belt', 'might-19 swim')], 'raises str', 'swim');
  add(17, b, null, [on('amulet', 'hale-19 wit-19')], 'raises con', 'raises int');
  add(3, c, null, [on('gloves', 'might-23')], 'raises str');
  add(20, b, 'chain-shirt', [on('bracers', 'proof:necrotic climb')], 'resistance', 'climb');
  add(7, c, null, [on('boots', 'swim', 'E')], 'swim');
  // As high already.
  add(20, [20, 10, 14, 10, 10, 10], null, [on('belt', 'might-19')], 'high already');
  add(18, [12, 12, 19, 10, 10, 10], null, [on('amulet', 'hale-19')], 'high already');
  add(15, [23, 12, 14, 10, 10, 10], 'plate-armor', [on('gloves', 'might-23 ward-1')], 'high already', 'ac');
  // More than one thing.
  add(4, a, null, [on('ring', 'ward-1 climb'), on('shield', 'boss-1', 'E')], S, 'ac', 'climb');
  add(11, a, null, [on('plate-armor', 'plate-2', 'E'), on('shield', 'boss-1 quick'), on('longsword', 'edge-3', 'E')], A, S, W);
  add(14, b, null, [on('ring', 'proof:fire'), on('cloak', 'proof:fire steady-1'), on('amulet', 'wit-19')], 'resistance', 'save', 'raises int');
  add(19, c, 'breastplate', [on('boots', 'swim climb'), on('circlet', 'steady-2', 'E'), on('rapier', 'edge-1', 'E')], W, no, 'climb', 'swim');
  add(8, b, null, [on('ring', 'ward-1'), on('cloak', 'ward-2', 'A'), on('bracers', 'steady-1')], bag, 'ac', 'save');
  return out;
}

function wornRows() {
  rowsOf('worn.jsonl', 'N', wornCases(), (c) => ({ hero: c.hero, armor: c.armor, made: c.made, derived: null, ...answered({ derived: null }, () => {
    let hero = { id: 'g4-ann', name: 'Ann', ruleset: '2024', species: 'human', background: null, classes: [{ class: 'fighter', subclass: null, level: c.hero.level }],
      abilities: { ...c.hero.scores }, abilityMethod: 'manual', currency: {}, hp: { current: 1, temp: 0 }, inventory: [] };
    if (c.armor) {
      const plain = equipment.armor.find((x) => x.id === c.armor);
      hero.inventory.push({ ...stock.carry({ ...plain, kind: 'armor' }), equipped: true });
    }
    let weapon = null;
    c.made.forEach((m, i) => {
      const rec = record(1000 + i, m.recipe);
      const got = drawer.handTo(rec, hero, { campaign: null });
      if (!got.ok) throw new Error(`handTo() refused a waiting thing: ${got.why}`);
      const { effects, bonus, ...plain } = got.entry;
      const entry = { ...(BREAK === 'made' ? plain : got.entry), equipped: m.equipped, attuned: m.attuned };
      hero = { ...got.hero, inventory: [...got.hero.inventory.slice(0, -1), entry] };
      if (entry.kind === 'weapon' && m.equipped) weapon = entry.name;
    });
    const d = given('derive()', deriveJs.derive(hero, SOURCES));
    const hit = weapon ? given(`derive().attacks for ${weapon}`, d.attacks.find((x) => x.name === weapon)) : null;
    return { derived: {
      scores: said('derive().abilities', d.abilities), ac: given('derive().ac', d.ac),
      saves: Object.fromEntries(ABILITIES.map((x) => [x, given(`derive().saves.${x}`, d.saves[x].mod)])),
      resistances: said('derive().resistances', d.resistances), speeds: { climb: d.speeds.climb || null, swim: d.speeds.swim || null },
      attack: hit && { to_hit: given('attackBonus', hit.attackBonus), damage_bonus: given('damageBonus', hit.damageBonus) },
    } };
  }) }));
}

/* ------------------------------------------------------------------ */
/* moves.jsonl                                                         */
/* ------------------------------------------------------------------ */

const LOOK = { name: 'Plain old thing', text: 'It has been in the rain.' };
function moveCases() {
  const out = [];
  // Each step is [the op, the word it is built to come to].
  const add = (what, state, steps, ...asks) => out.push({ n: out.length, what, state, steps: steps.map(([op]) => op),
    asks: [...steps.map(([op, why]) => (why === 'ok' ? `${op.op} done` : `why ${why}`)), ...(steps.length > 2 ? ['long'] : []),
      ...(state === 'veiled' || steps.some(([op, why]) => op.op === 'veil' && why === 'ok') ? ['veiled'] : []),
      ...(state === 'known' ? steps.filter(([, why]) => why === 'held' || why === 'ok').map(([op, why]) => `known ${op.op} ${why}${why === 'held' ? ('held' in op ? ' some' : ' none') : ''}`) : []), ...asks] });
  const t = tokenOf(1);
  const give = (to = 'g4-ann', day = 5) => ({ op: 'give', to, day });
  const veiling = (more = {}) => ({ op: 'veil', to: 'g4-ann', cover: LOOK, veil: t, day: 5, ...more });
  const change = (r) => ({ op: 'change', recipe: r });
  const shelf = (shopId = 'shop-inn', day = 6) => ({ op: 'shelf', shopId, day });
  const known = (n = 1, day = 9) => ({ op: 'known', said: n, day });
  const back = (held) => ({ op: 'back', ...(held === undefined ? {} : { held }) });
  const away = (held) => ({ op: 'throw', ...(held === undefined ? {} : { held }) });
  const ok = 'ok';
  add('ring', 'waiting', [[change(recipe('ring', 'ward-2')), ok]]);
  add('sword', 'waiting', [[change(recipe('greatsword', 'edge-2 glow', { name: ' Old  Harrow ' })), ok]]);
  add('belt', 'waiting', [[change(recipe('belt', 'might-23', { quirk: { words: ' It creaks. ' } })), ok], [give(), ok]]);
  add('shield', 'waiting', [[change(recipe('shield', 'proof:fire')), ok], [change(recipe('cloak', 'swim')), ok], [shelf(), ok]]);
  add('ring', 'waiting', [[change(recipe('ring', 'ward-1 ward-2')), 'problems']]);
  add('bow', 'waiting', [[change(null), 'problems'], [change(recipe('longbow', 'boss-1')), 'problems']]);
  add('flame', 'waiting', [[change(recipe('ring', 'climb')), 'not made']]);
  add('sash', 'waiting', [[change(recipe('ring', 'climb')), 'not made'], [give('g4-bo'), ok]]);
  add('sword', 'given', [[change(recipe('ring', 'climb')), 'state']]);
  add('plate', 'waiting', [[give(), ok]]);
  add('lamp', 'waiting', [[give(':chest', null), ok]], 'chest');
  add('avenger', 'waiting', [[give('g4-bo', 0), ok]]);
  add('boots', 'waiting', [[give('g4-ann', 2.5), ok]]);
  add('boots', 'waiting', [[give('', 5), 'hero']]);
  add('cloak', 'waiting', [[give(null), 'hero'], [give(7), 'hero'], [give(), ok]]);
  add('cloak', 'given', [[give('g4-bo'), 'state']]);
  add('cloak', 'shelf', [[give('g4-bo'), 'state'], [veiling(), 'state']]);
  add('ring', 'waiting', [[veiling(), ok]]);
  add('mail', 'waiting', [[veiling({ to: ':chest', day: 11 }), ok]], 'chest');
  add('poison', 'waiting', [[veiling({ cover: { name: ' Potion of\tHealing ', text: '  Red. ' } }), ok]]);
  add('dwarven', 'waiting', [[veiling({ cover: { name: 'Heavy armour' }, day: '3' }), ok], [known(1), ok]]);
  add('ring', 'waiting', [[veiling({ to: '' }), 'hero']]);
  add('ring', 'waiting', [[veiling({ cover: { name: '...' } }), 'cover'], [veiling({ cover: null }), 'cover']]);
  add('flame', 'waiting', [[veiling({ cover: { name: 'Sword', text: 'Is it a flame tongue? It is.' } }), 'cover'], [veiling(), ok]]);
  add('rope', 'waiting', [[veiling(), 'cover'], [give(), ok]]);
  add('ring', 'waiting', [[veiling({ veil: 'u-123' }), 'token'], [veiling({ veil: null }), 'token']]);
  add('sword', 'waiting', [[veiling({ veil: t.toUpperCase() }), 'token'], [veiling(), ok]]);
  add('shirt', 'waiting', [[shelf(), ok]]);
  add('scales', 'waiting', [[shelf('shop-inn', undefined), ok], [back(), ok]]);
  add('shirt', 'waiting', [[shelf(''), 'shop'], [shelf(3), 'shop']]);
  add('shirt', 'veiled', [[shelf(), 'state']]);
  add('sash', 'waiting', [[shelf(null), 'shop'], [shelf('shop-inn', 7), ok]]);
  add('ring', 'waiting', [[shelf(), ok], [back(4), ok], [shelf('shop-other', 9), ok]]);
  add('circlet', 'veiled', [[known(1), ok]]);
  add('circlet', 'veiled', [[known(3, null), ok], [known(1, 12), ok]]);
  add('circlet', 'veiled', [[known(0), 'nobody'], [known(1.5), 'nobody'], [known('1'), 'nobody']]);
  add('sword', 'known', [[known(0), 'nobody'], [known(null), 'nobody'], [known(1), ok]]);
  add('circlet', 'waiting', [[known(1), 'state']]);
  add('circlet', 'given', [[known(1), 'state'], [back(), ok]]);
  add('leather', 'veiled', [[back(1), 'held'], [back(0), ok]]);
  add('leather', 'veiled', [[back(), 'held'], [away(), 'held'], [away(2), 'held'], [away(0), ok]]);
  add('leather', 'veiled', [[back('0'), 'held'], [back(null), 'held']]);
  add('dirk', 'known', [[back(1), 'held']]);
  add('dirk', 'known', [[back(), 'held'], [back(0), ok]]);
  add('padded', 'known', [[away(2), 'held']]);
  add('padded', 'known', [[away(), 'held'], [away(0), ok]]);
  add('staff', 'known', [[known(2, 20), ok], [back(0), ok], [give('g4-bo', 21), ok]]);
  add('staff', 'waiting', [[back(0), 'state']]);
  add('charm', 'waiting', [[away(), ok]]);
  add('bell', 'given', [[away(), ok]]);
  add('mithral', 'shelf', [[away(3), ok]]);
  add('mithral', 'shelf', [[back(2), ok], [veiling({ cover: { name: 'Chain Mail' } }), ok], [known(1, 8), ok], [back(1), 'held'], [back(0), ok], [away(), ok]]);
  add('bulwark', 'waiting', [[veiling(), ok], [back(0), ok], [veiling({ veil: tokenOf(2), to: 'g4-bo' }), ok]]);
  add('lamp', 'waiting', [[{ op: 'lend', to: 'g4-ann' }, 'op']]);
  add('lamp', 'known', [[{ to: 'g4-ann' }, 'op'], [{ op: 'toString' }, 'op'], [{ op: 'GIVE', to: 'g4-ann' }, 'op']]);
  return out;
}

function moveRows() {
  rowsOf('moves.jsonl', 'V', moveCases(), (c) => {
    const none = c.steps.map((op) => ({ op, ok: null, why: null, record: null }));
    let before;
    try { before = record(c.n, whatOf(c.what), c.state); } catch (err) { return { before: null, steps: none, app_error: String(err.message) }; }
    let now = before;
    const steps = [...none];
    try {
      c.steps.forEach((op, i) => {
        const got = given('moveDrawer()', drawer.moveDrawer(copy(now), copy(op), BOOKS));
        const step = { op, ok: given('moveDrawer().ok', got.ok), why: given('moveDrawer().why', got.why), record: said('moveDrawer().record', got.record) };
        steps[i] = BREAK === 'drawer' ? { ...step, ok: true, record: copy(now) } : step;
        now = step.record;
      });
    } catch (err) { return { before, steps, app_error: String(err?.message || err) }; }
    return { before, steps };
  });
}

/* ------------------------------------------------------------------ */
/* hands.jsonl and veil.jsonl                                          */
/* ------------------------------------------------------------------ */

const lantern = { id: 'it-lantern', name: 'Lantern, Hooded', kind: 'gear', qty: 1, equipped: false, costCp: 500 };
const rations = { id: 'it-rations', name: 'Rations', kind: 'gear', qty: 6, equipped: false, note: 'Mostly cheese.' };
const PACKS = [[], [lantern], [lantern, rations], [rations]];
const heroNo = (n) => (n % 2 ? { id: 'g4-bo', name: 'Bo', inventory: copy(PACKS[n % 4]), currency: { gp: 3 } }
  : { id: 'g4-ann', name: 'Ann', inventory: copy(PACKS[n % 4]), currency: {} });
const CAMP = [{ id: 'g4-camp', day: 5 }, { id: 'g4-camp', day: 12 }, { id: 'g4-camp', day: 0 }];
const HANDED = ['ok', 'why', 'record_after', 'hero_after', 'entry', 'event'];

/** handTo(), as both files write it down. */
function handed(rec, hero, more) {
  const got = given('handTo()', drawer.handTo(copy(rec), copy(hero), more));
  return { ok: given('handTo().ok', got.ok), why: given('handTo().why', got.why), record_after: said('handTo().record', got.record),
    hero_after: said('handTo().hero', got.hero), entry: said('handTo().entry', got.entry), event: said('handTo().event', got.event) };
}

function handRows() {
  const cases = [];
  const add = (what, { state = 'waiting', hero = heroNo(cases.length), campaign = CAMP[cases.length % 3] } = {}) => cases.push({ n: 100 + cases.length, what, state, hero, campaign,
    asks: [state !== 'waiting' && hero ? 'state' : !hero ? 'hero' : 'done', ...(campaign ? [] : ['no campaign']), ...(RECIPES[what] ? [] : ['not made here'])] });
  for (const what of ['sword', 'plate', 'shield', 'ring', 'bow', 'boots', 'belt', 'padded', 'bulwark', 'circlet', 'flame', 'poison', 'sash', 'dwarven', 'bell', 'rope']) add(what);
  for (const what of ['dirk', 'cloak', 'charm', 'shirt']) add(what, { campaign: null });
  for (const state of ['given', 'shelf', 'veiled', 'known']) add('lamp', { state });
  add('mail', { hero: null });
  add('avenger', { hero: null, state: 'given' });
  rowsOf('hands.jsonl', 'H', cases, (c) => {
    const asked = { hero: c.hero, campaign: c.campaign };
    return withRecord(() => record(c.n, whatOf(c.what), c.state), { ...asked, ...nothing(...HANDED) }, (rec) => ({ ...asked, ...answered(nothing(...HANDED), () => {
      const out = handed(rec, c.hero, { campaign: c.campaign });
      return BREAK === 'drawer' ? { ...out, record_after: rec } : out;
    }) }));
  });
}

function veilRows() {
  const cases = [];
  const add = (what, cover, codes = [], { state = 'waiting', hero = heroNo(cases.length), campaign = CAMP[cases.length % 3], token = tokenOf(cases.length), why = null } = {}, ...asks) => {
    const done = !why && !codes.length && state === 'waiting' && hero;
    cases.push({ n: 200 + cases.length, what, cover, state, hero, campaign, token, asks: [done ? 'done' : 'refused', ...codes.map((c) => `code ${c}`),
      ...(why ? [`why ${why}`] : []), ...(done ? asks : []), ...(done && !RECIPES[what] ? ['not made here'] : [])] });
  };
  const [B, N] = ['on a base', 'no base'];
  const [H, Q, P] = ['base with stealth', 'base with strength', 'base with neither'];
  add('sword', { name: 'Longsword', text: 'Nicked, and too clean.' }, [], {}, B);
  add('bow', { name: '  A tall   bow ', text: '' }, [], {}, B);
  add('dirk', { name: 'Kitchen knife' }, [], {}, B);
  add('staff', { name: 'Walking stick', text: null }, [], { campaign: null }, B);
  add('plate', { name: 'Suit of plate', text: '  Someone was buried in it.\n' }, [], {}, B, H, Q);
  add('mail', { name: 'Chain Mail' }, [], {}, B, H, Q);
  add('padded', { name: 'Quilted coat', text: 'It smells of horse.' }, [], {}, B, H);
  add('shirt', { name: 'Mail shirt' }, [], { campaign: null }, B, P);
  add('leather', { name: 'Leathers', text: 'Soft.' }, [], {}, B, P);
  add('shield', { name: 'Shield' }, [], {}, B, P, 'the shield');
  add('bulwark', { name: 'Door on a strap', text: 'z'.repeat(600) }, [], {}, B, P, 'the shield');
  add('flame', { name: 'Longsword', text: 'Warm to the hand.' }, [], {}, B);
  add('avenger', { name: 'Greatsword' }, [], {}, B);
  add('scales', { name: 'Scale Mail', text: 'The scales are not metal.' }, [], {}, B, H);
  add('dwarven', { name: 'Short, broad plate' }, [], {}, B, H, Q);
  add('mithral', { name: 'Chain Mail', text: 'It hardly rattles.' }, [], {}, B, H, Q, 'its own stealth is gone');
  add('ring', { name: 'Ring' }, [], {}, N);
  add('ring', { name: 'Thin grey band', text: 'Scratched inside: "watchful".' }, [], {}, N);
  add('cloak', { name: 'Cloak', text: 'Mended at the hem.' }, [], {}, N);
  add('boots', { name: 'Wet boots' }, [], { campaign: null }, N);
  add('belt', { name: 'n'.repeat(80) }, [], {}, N);
  add('lamp', { name: 'Amulet', text: 'A bead of glass.' }, [], {}, N);
  add('circlet', { name: 'Crown of a doll' }, [], {}, N);
  add('poison', { name: 'Potion of Healing', text: 'Red, and it glitters.' }, [], {}, N);
  add('sash', { name: 'Blue sash' }, [], {}, N);
  add('charm', { name: 'Holed coin', text: 'Old.' }, [], { campaign: null }, N);
  add('bell', { name: 'Ship\'s bell' }, [], {}, N);
  // Refused.
  add('rope', { name: 'Old rope' }, ['plain']);
  add('rope', { name: '', text: '' }, ['plain', 'name']);
  add('rope', { name: 'A rope', text: 'Just a rope.' }, ['plain', 'tells']);
  add('ring', { name: '' }, ['name']);
  add('sword', { name: '--- ' }, ['name']);
  add('cloak', { name: 'c'.repeat(81) }, ['name']);
  add('cloak', null, ['name']);
  add('plate', { name: 12, text: 'ok' }, ['name']);
  add('ring', { name: 'Ring', text: 'w'.repeat(601) }, ['text']);
  add('shield', { name: 'Shield', text: 7 }, ['text']);
  add('charm', { name: '?', text: ['no'] }, ['name', 'text']);
  add('dirk', { name: 'thimble' }, ['tells']);
  add('boots', { name: 'Boots', text: 'They say: MARSH-WALKERS, made for the bog.' }, ['tells']);
  add('ring', { name: 'A ring, a Watchful Ring of the Gecko' }, ['tells']);
  add('flame', { name: 'Sword', text: 'The flame tongue of old.' }, ['tells']);
  add('mithral', { name: 'Mithral Armor' }, ['tells']);
  add('ring', LOOK, [], { token: 'u-short', why: 'token' });
  add('sword', LOOK, [], { token: null, why: 'token' });
  add('lamp', LOOK, [], { state: 'veiled', why: 'state' });
  add('lamp', LOOK, [], { state: 'given', why: 'state' });
  add('lamp', { name: '' }, ['name'], { state: 'shelf', why: 'state' });
  add('mail', LOOK, [], { hero: null, why: 'hero' });
  add('mail', { name: '' }, ['name'], { hero: null, state: 'known', why: 'hero' });
  const none = ['codes', ...HANDED];
  rowsOf('veil.jsonl', 'C', cases, (c) => {
    const asked = { hero: c.hero, campaign: c.campaign, cover: c.cover, token: c.token };
    return withRecord(() => record(c.n, whatOf(c.what), c.state), { ...asked, ...nothing(...none) }, (rec) => ({ ...asked, ...answered(nothing(...none), () => {
      const codes = said('coverProblems()', veil.coverProblems(copy(rec.thing), copy(c.cover)));
      const out = handed(rec, c.hero, { cover: copy(c.cover) || { name: '' }, token: c.token, campaign: c.campaign, equipment });
      if (BREAK === 'veil' && out.ok) {
        out.entry = { ...copy(rec.thing), id: out.entry.id, qty: 1, equipped: false, veil: c.token };
        out.hero_after = { ...out.hero_after, inventory: [...out.hero_after.inventory.slice(0, -1), out.entry] };
      }
      return { codes, ...out };
    }) }));
  });
}

/* ------------------------------------------------------------------ */
/* said.jsonl                                                          */
/* ------------------------------------------------------------------ */

function saidRows() {
  const cases = [];
  // A pack is a list of [what lies there, what is another than a fresh look].
  // "look" is this record's; "else" is another record's; "plain" has no token.
  const add = (what, packs, { state = 'veiled', campaign = CAMP[cases.length % 3], more = {} } = {}, ...asks) => cases.push({ n: 300 + cases.length, what, packs, state, campaign, more,
    asks: [...asks, ...(campaign ? [] : ['no campaign'])] });
  const look = (more = {}) => ['look', more];
  const other = ['else', {}];
  const plain = ['plain', {}];
  const [ONE, STACK, TWICE, BOTH, MOVED, NOBODY, NOTE, KNOWN, BESIDE] = ['one', 'stack', 'two in one pack', 'two heroes', 'not to', 'nobody', 'note', 'known', 'another veiled'];
  for (const what of ['ring', 'sword', 'plate', 'shield', 'flame', 'poison', 'sash']) add(what, [[look()]], {}, ONE);
  add('lamp', [[look({ qty: 2 })]], {}, STACK);
  add('bell', [[plain, look({ qty: 5, equipped: true })]], { campaign: null }, STACK);
  add('poison', [[look({ qty: 3, note: 'For the duke.' })]], {}, STACK, NOTE);
  add('dirk', [[look({ qty: 2 }), plain]], {}, STACK);
  add('charm', [[], [look({ qty: 2 })]], {}, STACK, MOVED);
  add('lamp', [[look({ qty: 4 }), look({ qty: 1 })]], {}, STACK, TWICE);
  add('staff', [[look({ qty: 0 }), look({ qty: 'x' }), look({ qty: 1.5 })]], {}, TWICE);
  add('boots', [[look(), plain, look({ equipped: true })]], { campaign: null }, TWICE);
  add('cloak', [[look({ note: 'Mine.' }), look({ note: '' })], [plain]], {}, TWICE, NOTE);
  add('ring', [[look()], [look({ equipped: true })]], {}, BOTH);
  add('bow', [[look({ equipped: true, attuned: true })], [plain, look()]], {}, BOTH);
  add('poison', [[look({ qty: 2 })], [look({ qty: 7 })], [plain]], {}, BOTH, STACK);
  add('flame', [[look()], [plain], [look({ note: 'Ask the smith.' })]], { campaign: null }, BOTH, NOTE);
  add('lamp', [[look(), look()], [look()], [look()]], {}, BOTH, TWICE);
  add('belt', [[], [look()]], {}, MOVED);
  add('mail', [[plain], [look({ equipped: true, note: 'Too big for Ann.' })]], {}, MOVED, NOTE);
  add('circlet', [[], [], [look()]], {}, MOVED);
  add('ring', [[look()]], { more: { to: 'g4-gone' } }, MOVED);
  add('leather', [[look()]], { more: { to: ' ' } }, MOVED);
  add('sword', [[]], {}, NOBODY);
  add('sword', [[plain], [plain]], {}, NOBODY);
  add('avenger', [[other], []], {}, NOBODY, BESIDE);
  add('ring', [[plain]], { state: 'known', campaign: null }, NOBODY, KNOWN);
  add('ring', [[look()]], { state: 'given', more: { veil: null, cover: null } }, NOBODY);
  add('ring', [[look()]], { state: 'waiting', more: { veil: null, cover: null } }, NOBODY);
  add('shirt', [[look()]], { state: 'known' }, KNOWN);
  add('padded', [[plain], [look({ equipped: true })]], { state: 'known' }, KNOWN, MOVED);
  add('scales', [[look({ note: 'Still?' }), other]], { state: 'known' }, KNOWN, NOTE, BESIDE);
  add('mithral', [[other, look()]], {}, BESIDE);
  add('dwarven', [[look({ equipped: true }), plain, other], [other]], {}, BESIDE);
  add('bulwark', [[look({ charges: 3, attuned: true, equipped: true })]], {}, ONE);

  const names = [['g4-ann', 'Ann'], ['g4-bo', 'Bo'], ['g4-cy', 'Cy']];
  rowsOf('said.jsonl', 'D', cases, (c) => {
    const bare_ = (rec) => c.packs.map((pack, h) => ({ id: names[h][0], name: names[h][1], currency: { gp: h }, inventory: pack.map(([kind, more], i) => {
      const id = `it-${h}-${i}`;
      if (kind === 'plain') return { ...lantern, id };
      const token = kind === 'look' ? rec?.veil || tokenOf(c.n) : tokenOf(9000 + c.n);
      return { id, name: 'Odd trinket', kind: 'gear', qty: 1, equipped: false, costCp: 0, veil: token, text: 'Dull, and older than it looks.', ...more };
    }) }));
    const none = nothing('holders', 'after', 'record_after', 'again');
    return withRecord(() => record(c.n, whatOf(c.what), c.state, c.more), { heroes: bare_(null), campaign: c.campaign, ...none }, (rec) => {
      const heroes = bare_(rec);
      return { heroes, campaign: c.campaign, ...answered(none, () => {
        const tell = (list, r) => list.map((hero) => given('sayTo()', drawer.sayTo(copy(r), copy(hero), c.campaign)));
        const got = tell(heroes, rec);
        const sum = got.reduce((n, g) => n + given('sayTo().said', g.said), 0);
        const moved = given('moveDrawer()', drawer.moveDrawer(copy(rec), { op: 'known', said: sum, day: c.campaign?.day ?? null }, BOOKS)).record;
        return {
          holders: said('heldBy()', drawer.heldBy(copy(rec), copy(heroes))),
          after: got.map((g, i) => ({ hero: BREAK === 'veil' ? heroes[i] : said('sayTo().hero', g.hero), said: g.said, event: said('sayTo().event', g.event) })),
          record_after: said('moveDrawer().record', moved),
          again: tell(got.map((g) => g.hero), moved).map((g) => given('sayTo().said', g.said)),
        };
      }) };
    });
  });
}

/* ------------------------------------------------------------------ */
/* shelf.jsonl                                                         */
/* ------------------------------------------------------------------ */

const STOCKED = [
  [{ key: 'q1-rope', name: 'Rope', priceCp: 110, qty: 3, reserve: false }],
  [{ key: 'q1-torch', name: 'Torch', priceCp: 1, qty: 12, reserve: false }, { key: 'q2-mirror', name: 'Mirror', priceCp: 600, qty: 1, reserve: true }],
  [],
  [{ key: 'q1-spyglass', name: 'Spyglass', priceCp: 99000, qty: 1, reserve: true }, { key: 'q2-lute', name: 'Lute', priceCp: 3500, qty: 2, reserve: false },
    { key: 'q3-tent', name: 'Tent', priceCp: 200, qty: 4, reserve: false }],
];

function shelfCases() {
  const out = [];
  // A put is [what, the price, the count, the state]; a price is a number, or '=' for just what it is worth.
  const add = (puts, { reserved = [], removed = [], same = [], stocked = STOCKED[out.length % 4] } = {}, ...asks) => {
    const good = puts.filter(([, p, q = 1, s = 'waiting'], i) => s === 'waiting' && p !== 0 && p !== 1.5 && Number.isInteger(q) && q > 0 && q < 100 && !same.includes(i));
    const place = (i) => puts[i][0];
    const stays = good.filter((p) => !removed.includes(puts.indexOf(p)));
    const made = stays.map(([w]) => w).filter((w) => RECIPES[w]);
    const tags = [
      ...made.map((w) => `made ${KIND_OF[w]}`), ...(made.length ? ['made'] : []), ...(made.some((w) => ['weapon', 'armor', 'shield'].includes(KIND_OF[w])) ? ['made, plain comes back'] : []),
      ...(made.some((w) => COMMON.includes(w)) ? ['made, common'] : []),
      ...(reserved.length ? ['reserved'] : []), ...(reserved.some((i) => RECIPES[place(i)]) ? ['made reserved'] : []),
      ...(removed.some((i) => RECIPES[place(i)]) ? ['made removed'] : []),
      ...(good.length < puts.length ? ['refuse'] : []), ...(puts.some(([, , , s]) => s === 'veiled') ? ['veiled put'] : []),
      ...(stays.some(([w]) => ['sash'].includes(w) || w === 'charm') ? ['own'] : []), ...(stays.some(([w]) => ['flame', 'avenger', 'scales', 'dwarven', 'mithral'].includes(w)) ? ['book'] : []),
      ...(stays.some(([w]) => ['avenger', 'dwarven', 'scales'].includes(w)) ? ['book, bonus'] : []),
    ];
    out.push({ n: 400 + out.length * 5, puts, reserved, removed, same, stocked, asks: [...new Set([...tags, ...asks])] });
  };
  const [LESS, MORE, SAME] = ['for less', 'for as much', 'for just that'];
  add([['sword', 30000]], {}, LESS);
  add([['plate', 600000]], {}, MORE);
  add([['shield', '=']], {}, MORE, SAME);
  add([['ring', 390000, 1]], { reserved: [0] }, LESS);
  add([['staff', 10000], ['lamp', 12000, 3]], {}, LESS, MORE);
  add([['padded', 9000, 2]], {}, LESS);
  add([['shirt', 16000, 2], ['boots', 41000]], { reserved: [1] }, MORE);
  add([['bow', '='], ['belt', 500000]], { removed: [1] }, MORE, SAME);
  add([['cloak', 40000], ['bulwark', 1]], { removed: [0] }, LESS);
  add([['dirk', 39999], ['mail', 407500], ['circlet', '=']], { reserved: [0], removed: [2] }, LESS);
  add([['leather', 5000000]], { reserved: [0] }, MORE);
  add([['lamp', 11500, 99], ['staff', 11500]], { removed: [1] }, MORE);
  add([['flame', 390000]], {}, LESS);
  add([['avenger', 20000000], ['sword', 45000]], { reserved: [1] }, MORE);
  add([['dwarven', 4200000], ['rope', 100]], {}, MORE);
  add([['sash', 460000]], {}, MORE);
  add([['charm', 35000], ['ring', 450000]], { reserved: [1] }, MORE);
  add([['sash', 1], ['mithral', 50000]], { reserved: [0] }, LESS);
  // To refuse: not in the drawer, the same one twice, no price, no count.
  add([['sword', 40000, 1, 'veiled'], ['sword', 41000]], {}, LESS);
  add([['ring', 40000, 1, 'veiled']], {});
  add([['ring', 400000], ['ring', 400000]], { same: [1] }, MORE);
  add([['boots', 40000], ['boots', 44000, 2], ['shield', 0]], { same: [1], reserved: [0] }, MORE);
  add([['plate', 0]], {});
  add([['cloak', 1.5], ['cloak', 40000, 0], ['cloak', 40000, 100], ['cloak', 40000, 2]], {}, MORE);
  add([['lamp', 10000, 1, 'given'], ['lamp', 10000, 1, 'shelf'], ['lamp', 10000, 1, 'known'], ['scales', 390000]], {}, LESS);
  add([['bell', 10000]], { removed: [0] });
  return out;
}

/** What the desk does with a draft, up to the server's part. `ask` is what the server is asked. */
function shelfRow(c) {
  const none = nothing('opened', 'drawn', 'extra', 'stranger', 'bought', 'later', 'counter');
  let puts;
  try {
    puts = c.puts.map(([what, priceCp, qty = 1, state = 'waiting'], i) => {
      const rec = record(c.same.includes(i) ? c.n : c.n + i, whatOf(what), state);
      return { record: rec, priceCp: priceCp === '=' ? rec.thing.costCp : priceCp, qty, accepted: null };
    });
  } catch (err) { return { row: { stocked: c.stocked, puts: null, reserved: c.reserved, removed: c.removed, ...none, app_error: String(err.message) }, ask: null }; }
  const asked = { stocked: c.stocked, puts, reserved: c.reserved, removed: c.removed };
  let ask = null;
  const got = answered(none, () => {
    let draft = { id: `shop-g4-${c.n}`, name: 'The Test Bench', type: 'general', size: 'town', campaignId: 'g4-camp', standing: 0, factionId: null, holdBack: false,
      stock: c.stocked.map(({ reserve, ...r }) => ({ ...r, kind: 'gear', costCp: r.priceCp, ...(reserve ? { reserve: true } : {}) })) };
    const keys = puts.map((p) => {
      const rec = BREAK === 'drawer' ? { ...p.record, state: 'waiting' } : p.record;
      const next = given('putOnShelf()', drawer.putOnShelf(draft, copy(rec), { priceCp: p.priceCp, qty: p.qty }));
      p.accepted = next !== draft && next.stock.length > draft.stock.length;
      draft = next;
      return p.accepted ? next.stock.at(-1).key : null;
    });
    for (const i of c.reserved) draft = stock.editShelf(draft, { op: 'reserve', key: keys[i], on: true });
    const off = c.removed.map((i) => draft.stock.find((r) => r.key === keys[i])).filter(Boolean);
    for (const r of off) draft = stock.editShelf(draft, { op: 'remove', key: r.key });
    const { shop, drawn: drew } = given('openDraft()', drawer.openDraft(draft));
    const rowOf = ({ key }) => given('a row of openDraft().drawn', shop.stock.find((r) => r.key === key));
    const buys = (rows, characterId) => rows.map((row) => ({ key: row.key, hero: characterId,
      event: { id: `buy-${row.key}`, ts: AT, ...market.purchaseEvent({ shop, row, priceCp: row.priceCp, characterId }, { id: 'g4-camp', day: 1 }) } }));
    const sold = drew.map(rowOf).flatMap((row) => Array.from({ length: row.qty }, () => market.purchaseEvent({ shop, row, priceCp: row.priceCp, characterId: 'own' }, { id: 'g4-camp', day: 1 })));
    const left = given('standing()', stock.standing(shop, sold, null, 365)).left;
    ask = { shop: copy(shop), buys: [...buys(shop.stock, 'own'), ...buys(shop.stock, 'other'), ...buys(off, 'own')] };
    return {
      opened: shop.stock.map((r) => ({ key: r.key, name: r.name, priceCp: r.priceCp, qty: r.qty, reserve: r.reserve === true, words: r.text ?? null })),
      drawn: said('openDraft().drawn', drew), extra: ['holdBack', 'drawn'].filter((k) => k in shop), stranger: null,
      bought: drew.map(rowOf).map((r) => { const { text, ...entry } = stock.carry(r, r.priceCp); return copy(BREAK === 'drawer' || text === undefined ? entry : { ...entry, text }); }),
      later: drew.map(({ key }) => given('standing().left', left[key])), counter: null,
    };
  });
  return { row: { ...asked, ...got }, ask };
}

/* ------------------------------------------------------------------ */
/* routes.jsonl and kept.jsonl: what the server is asked               */
/* ------------------------------------------------------------------ */

const COPY_DAY = '2026-12-01';
/** Every kind the server saves but the drawer: a backup and the finder read them whole. */
const KINDS = ['characters', 'campaigns', 'homebrew', 'npcs', 'pages', 'preps', 'shops', 'encounters', 'maps', 'trades', 'chests', 'custom-monsters', 'custom-items', 'custom-spells', 'profiles'];

function routePlan() {
  // Each has a name and a word that stand nowhere else.
  const thing = (n, base, p, name, word) => ({ ...record(n, recipe(base, p, { name, quirk: { words: `It whispers ${word} at dusk.` } })), word });
  const at = (rec, op) => {
    const got = drawer.moveDrawer(rec, op, BOOKS);
    if (!got.ok) throw new Error(`moveDrawer() refused to set the table: ${got.why}`);
    return { ...got.record, word: rec.word };
  };
  const cover = { name: 'Tarnished clasp', text: 'It was sewn into a hem.' };
  const camp = { id: 'g4-camp', day: 5 };
  const hero = (id, name, inventory) => ({ id, name, ruleset: '2024', species: 'human', classes: [{ class: 'fighter', level: 3 }], campaignId: 'g4-camp',
    abilities: scoresOf([15, 14, 13, 10, 12, 8]), hp: { current: 20, temp: 0 }, inventory, currency: { gp: 5 } });
  const waits = thing(601, 'ring', 'ward-1 climb', 'Orvandil Loop', 'brindlemere');
  const own = { ...record(602, 'bell'), thing: { name: 'Skarnhollow Bell', kind: 'magic', rarity: 'Rare', text: 'It tolls for quellwick alone.' }, word: 'quellwick' };
  const hurt = thing(603, 'longsword', 'edge-2', 'Vesperthorn', 'ashgrimble');
  const later = thing(604, 'cloak', 'hush', 'Duskmantle of Ryme', 'fennelgate');
  const goes = thing(605, 'boots', 'swim', 'Merrowstep', 'oxbarrow');
  const looked = thing(606, 'amulet', 'hale-19', 'Heartwood Seal', 'tamsinlode');
  const first = drawer.handTo(looked, hero('g4-kim', 'Kim', []), { cover, token: tokenOf(606), campaign: camp, equipment });
  if (!first.ok) throw new Error(`handTo() refused to set the table: ${first.why}`);
  const veiled = { ...first.record, word: looked.word };
  const given_ = at(thing(607, 'belt', 'might-19', 'Oxgate Girdle', 'pellowreach'), { op: 'give', to: 'g4-kim', day: 5 });
  const shop = { id: 'shop-g4', name: 'The Open Door', type: 'general', size: 'town', campaignId: 'g4-camp', standing: 0, holdBack: false,
    stock: [{ key: 'q1-rope', name: 'Rope', kind: 'gear', costCp: 100, priceCp: 110, qty: 2 }] };
  const plain = ({ word, ...rec }) => rec;
  const secret = (list) => list.flatMap((r) => [r.thing.name, r.word, r.id]);

  // After: one is changed, one given, one veiled, one thrown away, and the one that was damaged is put right.
  const changed = { ...at({ ...waits }, { op: 'change', recipe: recipe('ring', 'steady-1', { name: 'Loop of Yarrowdeep', quirk: { words: 'It whispers candlewrack at dusk.' } }) }), word: 'candlewrack' };
  const gone = drawer.handTo(own, hero('g4-lou', 'Lou', []), { campaign: camp });
  const second = drawer.handTo(later, gone.hero, { cover: { name: 'Grey cloak', text: '' }, token: tokenOf(604), campaign: { ...camp, day: 6 }, equipment });
  if (!gone.ok || !second.ok) throw new Error('handTo() refused to set the table');
  const stories = (...list) => list.map((e, i) => ({ id: `ev-g4-${e.characterId}-${i}`, ts: AT, campaignId: 'g4-camp', ...e }));
  const turns = { after: [['PUT', `/api/drawer/${changed.id}`, plain(changed)], ['PUT', `/api/drawer/${own.id}`, gone.record && plain(gone.record)],
    ['PUT', `/api/drawer/${later.id}`, plain(second.record)], ['DELETE', `/api/drawer/${goes.id}`, null],
    ['PUT', '/api/characters/g4-lou', second.hero], ['POST', '/api/events', stories(gone.event, second.event).map((e, i) => ({ ...e, id: `ev-g4-after-${i}` }))]] };
  const closed = {
    whole: [waits, own, hurt, later, goes, veiled],
    damaged: [waits, own, hurt, later, goes, veiled],
    after: [changed, hurt, { ...second.record, word: later.word }, veiled],
  };

  const asks = [];
  const add = (kase, reader, method, route, names = null, sent = null) => {
    const about = names === veiled.id || (kase === 'after' && names === later.id) || /^\/api\/(characters|events)/.test(route);
    asks.push({ row: about ? 'FORGE-03' : 'FORGE-02', reader, method, path: reader === 'as_player' ? `${route}${route.includes('?') ? '&' : '?'}as=g4-kim` : route,
      names, case: kase, sent: sent && JSON.stringify(sent), secrets: secret(closed[kase]) });
  };
  const everybody = ['player', 'other', 'unseated', 'as_player'];
  const one = (id) => `/api/drawer/${id}`;
  const lists = ['/api/drawer', '/api/drawer?light=1', '/api/drawer?whole=1'];
  const heard = ['/api/changes?since=0', '/api/stream?since=0', '/api/events?limit=0', '/api/events?limit=0&own=*', '/api/events?cursor=', '/api/copies', '/api/health', '/api/table'];
  const dms = (kase, id) => [...lists.map((l) => [l, null]), [one(id), id]].forEach(([route, names]) => add(kase, 'dm', 'GET', route, names));
  const reads = (kase, routes) => { for (const reader of everybody) for (const [route, names] of routes) add(kase, reader, 'GET', route, names); };
  const whole = (list) => list.map((r) => [r, null]);

  dms('whole', waits.id);
  reads('whole', [...whole(lists), [one(waits.id), waits.id], [`${one(waits.id)}/picture`, waits.id], ...whole(heard), ...KINDS.map((k) => [`/api/${k}?whole=1`, null]),
    [one(veiled.id), veiled.id], [`${one(veiled.id)}/picture`, veiled.id], ['/api/characters/g4-kim', null], [one(given_.id), given_.id]]);
  const { id } = waits;
  const other = { name: 'Changed by hand' };
  for (const reader of ['player', 'other', 'unseated']) {
    add('whole', reader, 'PUT', one(id), id, { id, state: 'waiting', thing: other });
    add('whole', reader, 'PUT', `${one(id)}?changed=thing`, id, { id, thing: other });
    add('whole', reader, 'PUT', `${one(id)}?new=1`, id, { id, state: 'waiting', thing: other });
    add('whole', reader, 'POST', '/api/copies/restore', id, { kind: 'drawer', id, day: COPY_DAY });
    add('whole', reader, 'DELETE', one(id), id);
  }
  dms('damaged', waits.id);
  reads('damaged', [...whole(lists), [one(hurt.id), hurt.id], ['/api/copies', null], ['/api/changes?since=0', null]]);
  for (const reader of ['player', 'other', 'unseated']) {
    add('damaged', reader, 'PUT', one(hurt.id), hurt.id, { id: hurt.id, state: 'waiting', thing: other });
    add('damaged', reader, 'DELETE', one(hurt.id), hurt.id);
    add('damaged', reader, 'POST', '/api/copies/restore', hurt.id, { kind: 'drawer', id: hurt.id, day: COPY_DAY });
  }
  dms('after', changed.id);
  reads('after', [...whole(lists), [one(changed.id), changed.id], [one(later.id), later.id], ...whole(heard), ['/api/characters?whole=1', null], ['/api/characters/g4-lou', null],
    ['/api/trades?whole=1', null], ['/api/chests?whole=1', null]]);
  for (const reader of ['player', 'other', 'unseated']) {
    add('after', reader, 'PUT', one(later.id), later.id, { id: later.id, state: 'waiting', thing: other });
    add('after', reader, 'DELETE', one(later.id), later.id);
  }
  return {
    day: COPY_DAY, damaged: hurt.id, mended: plain(hurt), turns, asks,
    before: [['campaigns', { id: 'g4-camp', name: 'The Long Road', active: true, day: 5 }], ...[waits, own, hurt, later, goes, veiled, given_].map((r) => ['drawer', plain(r)]),
      ['characters', first.hero], ['characters', hero('g4-lou', 'Lou', [])], ['shops', shop]],
    seats: { player: 'g4-kim', other: 'g4-lou' },
    events: stories(first.event, { type: 'session_marker', characterId: null, payload: { label: 'Session one' } }),
  };
}

function keptCases() {
  const look = { id: 'it-1', name: 'Odd trinket', kind: 'gear', qty: 1, equipped: false, costCp: 0, veil: tokenOf(700), text: 'Dull.' };
  const mail = { ...look, id: 'it-2', name: 'Chain Mail', kind: 'armor', category: 'Heavy Armor', weight: '55 lb.', ac: '16', strength: 'Str 13', stealth: 'Disadvantage', base: 'Chain Mail', costCp: 7500,
    veil: tokenOf(701) };
  const blade = { ...look, id: 'it-3', name: 'Longsword', kind: 'weapon', category: 'Martial Melee Weapons', weight: '3 lb.', damage: '1d8 Slashing', properties: 'Versatile (1d10)', mastery: 'Sap',
    base: 'Longsword', costCp: 1500, veil: tokenOf(702) };
  const truth = { rarity: 'Rare', attunement: true, magical: true, made: true, effects: [{ type: 'ac_bonus', value: 1 }], bonus: 1 };
  const [TAKE, TOKEN, NONE, ARMOUR] = ['take away', 'no token', 'nothing to do', 'strength and stealth'];
  const packs = [
    [[{ ...look, ...truth }, lantern], TAKE],
    [[{ ...mail, ...truth, magic: 'Dwarven Plate' }], TAKE, ARMOUR],
    [[{ ...blade, bonus: 3, magic: 'Holy Avenger' }, { ...look, rarity: 'Rare' }], TAKE],
    [[{ ...look, attuned: true, charges: 3, dmOnly: true, custom: true }], TAKE],
    [[{ ...look, category: { true: 'Watchful Ring' }, weight: ['a', 'list'] }, rations], TAKE],
    [[{ ...mail, strength: ['Str 15'], stealth: 'Disadvantage', secret: 'It is cursed.' }], TAKE],
    [[{ ...mail, listCp: 400000, valueGp: 4000 }, { ...mail, id: 'it-9', veil: tokenOf(703) }], TAKE, ARMOUR],
    [[{ ...look, qty: 2, note: 'Ours?', text: { md: 'the truth' } }], TAKE],
    [[{ ...lantern, veil: '' }], TOKEN],
    [[{ ...rations, veil: null, rarity: 'Common' }, look], TOKEN],
    [[{ ...lantern, veil: 7, effects: [] }, { ...rations, veil: ['u-1'] }], TOKEN],
    [[look, lantern], NONE],
    [[mail, blade], NONE, ARMOUR],
    [[{ ...lantern, rarity: 'Rare', effects: [{ type: 'save_bonus', value: 1 }], text: 'A told thing keeps its words.' }], NONE],
  ];
  const cases = [];
  packs.forEach(([sent, ...asks], i) => {
    // Everybody sends each of them, whole and in part by turns.
    for (const [k, by] of ['dm', 'player', 'solo'].entries()) {
      if (by === 'solo' && i % 2) continue;
      cases.push({ by, how: (i + k) % 2 ? 'changed' : 'whole', sent: copy(sent), asks: [...asks, by, (i + k) % 2 ? 'changed' : 'whole'] });
    }
  });
  return cases;
}

/** The three files the server has a part in. */
function serverRows() {
  const shelf = shelfCases();
  built['shelf.jsonl'] = shelf;
  const desk = shelf.map(shelfRow);
  let plan;
  try { plan = routePlan(); } catch (err) { return fail(`the drawer for the server could not be made: ${err.message}`); }
  const kept = keptCases();
  built['routes.jsonl'] = plan.asks.map((q) => ({ ...q, asks: [q.reader, q.case, q.row, q.reader === 'dm' ? 'dm' : 'not the dm', ...(q.names ? ['names'] : []),
    ...(q.method === 'GET' ? [] : [`${q.method}${/changed=/.test(q.path) ? ' part' : /new=/.test(q.path) ? ' new' : ''} by ${q.reader}`]),
    ...['trades', 'chests'].filter((k) => q.path.startsWith(`/api/${k}?whole=1`)).map((k) => `${k} by ${q.reader}`)] }));
  built['kept.jsonl'] = kept;
  const hero = { ruleset: '2024', species: 'human', classes: [{ class: 'fighter', level: 1 }], abilities: scoresOf([15, 14, 13, 10, 12, 8]), hp: { current: 10, temp: 0 }, inventory: [], currency: {} };
  const asked = JSON.stringify({ break: BREAK, hero, shelf: desk.map((d) => d.ask).filter(Boolean), routes: { ...plan, asks: plan.asks.map(({ row, secrets, ...q }) => q) },
    kept: kept.map(({ by, how, sent }) => ({ by, how, sent })) });
  const run = spawnSync('python3', [path.join(ROOT, 'tools/g4_collect.py')], { input: asked, encoding: 'utf8', maxBuffer: 1 << 28, cwd: ROOT, env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
  if (run.error) fail(`python3 could not be started: ${run.error.message}`);
  let got = null;
  let why = '';
  try { got = JSON.parse(run.stdout); } catch { why = `the server's part ended early: ${String(run.stderr).trim().split('\n').at(-1)}`; }
  const answer = (list, i) => list?.[i] || { error: why || 'the server\'s part gave no answer' };

  let n = 0;
  files['shelf.jsonl'] = desk.map(({ row, ask }, i) => {
    const id = num('S', i);
    if (!ask) return { id, ...row };
    const { stranger = null, ok = null, error } = answer(got?.shelf, n);
    n += 1;
    return { id, ...row, stranger: stranger ?? null, counter: ok && ask.buys.map(({ key, hero: who }, k) => ({ key, hero: who, ok: ok[k] })), ...(error ? { app_error: error } : {}) };
  });
  files['routes.jsonl'] = plan.asks.map((q, i) => {
    const { status = null, raw = null, twin = null, error } = answer(got?.routes, i);
    return { id: num('Q', i), ...q, status, raw, twin, ...(error ? { app_error: error } : {}) };
  });
  files['kept.jsonl'] = kept.map(({ by, how, sent }, i) => {
    const { status = null, read = null, listed = null, error } = answer(got?.kept, i);
    return { id: num('K', i), by, how, sent, status, read, listed, ...(error ? { app_error: error } : {}) };
  });
  return null;
}

/* ------------------------------------------------------------------ */
/* what the contract promises of the cases                             */
/* ------------------------------------------------------------------ */

const all = (n, ...words) => Object.fromEntries(words.map((w) => [w, n]));
const PROMISED = {
  'made.jsonl': { all: 64, unit: ['recipe'], asks: { sound: 36, wrong: 26, two: 16, crosses: 6, 'own name': 4, 'own words': 4, 'many codes': 4, stealth: 4, strength: 2, 'asks nothing': 2,
    ...all(6, 'weapon', 'armor', 'shield', 'worn'), ...all(3, 'Common', 'Uncommon', 'Rare', 'Very Rare', 'Legendary'),
    ...all(2, 'base', 'none', 'many', 'unknown', 'fit', 'twice', 'type', 'quirk', 'name', 'taken') } },
  'rolls.jsonl': { all: 36, unit: ['asked'], asks: { 'no answer': 3, listed: 12, ...all(3, 'fits weapon', 'fits armor', 'fits shield', 'fits worn'),
    ...all(2, 'rarity Common', 'rarity Uncommon', 'rarity Rare', 'rarity Very Rare', 'rarity Legendary') } },
  'worn.jsonl': { all: 36, unit: ['hero', 'armor', 'made'], asks: { 'not attuned': 6, 'not attuned, a bonus': 1, 'not worn': 4, weapon: 8, armor: 4, shield: 4, 'two things': 4, 'high already': 3,
    ...all(1, 'ac', 'save', 'raises str', 'raises con', 'raises int', 'resistance', 'climb', 'swim') } },
  'moves.jsonl': { all: 48, unit: ['before', 'steps'], asks: { long: 8, veiled: 6, chest: 1, 'known back held some': 1, 'known back held none': 1, 'known throw held some': 1, 'known throw held none': 1,
    'known back ok': 1, 'known throw ok': 1, ...all(4, 'change done', 'give done', 'veil done', 'shelf done', 'known done', 'back done', 'throw done'),
    ...all(2, 'why state', 'why not made', 'why problems', 'why hero', 'why cover', 'why token', 'why shop', 'why nobody', 'why held', 'why op') } },
  'hands.jsonl': { all: 22, unit: ['record', 'hero', 'campaign'], asks: { done: 16, state: 3, hero: 1, 'no campaign': 4, 'not made here': 4 } },
  'shelf.jsonl': { all: 22, unit: ['stocked', 'puts', 'reserved', 'removed'], asks: { made: 12, 'made, plain comes back': 3, 'made, common': 3, reserved: 6, 'made reserved': 4, 'made removed': 4, refuse: 6,
    'veiled put': 2, own: 2, book: 2, 'book, bonus': 1, 'for less': 4, 'for as much': 4, 'for just that': 1, ...all(1, 'made weapon', 'made armor', 'made shield', 'made worn') } },
  'routes.jsonl': { all: 80, unit: ['reader', 'method', 'path', 'case', 'sent'], asks: { 'not the dm': 70, 'FORGE-03': 12, damaged: 8, after: 16, names: 30,
    ...all(1, ...['player', 'other', 'unseated'].flatMap((r) => ['PUT', 'PUT part', 'PUT new', 'POST', 'DELETE'].map((m) => `${m} by ${r}`))),
    ...all(1, ...['player', 'other', 'unseated', 'as_player'].flatMap((r) => [`trades by ${r}`, `chests by ${r}`])) } },
  'veil.jsonl': { all: 44, unit: ['record', 'hero', 'campaign', 'cover', 'token'], asks: { done: 22, refused: 16, 'on a base': 10, 'no base': 8, 'not made here': 6, 'base with stealth': 4,
    'base with strength': 2, 'base with neither': 2, 'the shield': 1, 'its own stealth is gone': 1, ...all(3, 'code plain', 'code name', 'code text', 'code tells') } },
  'said.jsonl': { all: 32, unit: ['record', 'heroes', 'campaign'], asks: { stack: 6, 'two in one pack': 4, 'two heroes': 5, 'not to': 4, nobody: 5, note: 4, known: 4, 'no campaign': 3, 'another veiled': 3 } },
  'kept.jsonl': { all: 24, unit: ['by', 'how', 'sent'], asks: { 'take away': 14, 'no token': 4, 'nothing to do': 4, 'strength and stealth': 3, dm: 8, player: 8, solo: 4, whole: 8, changed: 8 } },
};

/** The numbers the contract says a run holds, counted over the CASES. Not one of these reads an answer. */
function shortOf() {
  const out = [];
  for (const [file, { all: least, unit, asks }] of Object.entries(PROMISED)) {
    const cases = built[file];
    if (cases.length < least) out.push(`${file}: ${cases.length} cases, and the contract says ${least}`);
    if (files[file].length !== cases.length) out.push(`${file}: ${cases.length} cases and ${files[file].length} rows`);
    for (const [what, n] of Object.entries(asks)) {
      const have = cases.filter((c) => c.asks.includes(what)).length;
      if (have < n) out.push(`${file}: ${have} cases built for "${what}", and the contract says ${n}`);
    }
    const strip = (row) => JSON.stringify(unit.map((k) => (k === 'steps' ? row.steps.map((s) => s.op) : k === 'puts' ? (row.puts || []).map(({ accepted, ...p }) => p) : row[k])));
    // A row the app could not even begin has nothing to tell it by.
    const units = files[file].filter((r) => !r.app_error).map(strip);
    if (new Set(units).size !== units.length) out.push(`${file}: two cases are one unit`);
  }
  for (const id of QUIRKS) if (!built['made.jsonl'].some((c) => c.asks[0] === 'sound' && c.recipe.quirk?.id === id)) out.push(`made.jsonl: no sound recipe has the quirk ${id}`);
  return out;
}

madeRows();
rollRows();
wornRows();
moveRows();
handRows();
veilRows();
saidRows();
serverRows();

const short = shortOf();
if (short.length) fail(`the cases do not hold what the contract says:\n  ${short.join('\n  ')}`);
const rows = {};
for (const name of Object.keys(PROMISED)) {
  rows[name] = files[name].length;
  await writeFile(path.join(RUN, name), `${files[name].map((l) => JSON.stringify(l)).join('\n')}\n`);
}
await writeFile(path.join(RUN, 'manifest.json'), `${JSON.stringify({
  contract: 'G4', version: version.trim(), break: BREAK, rows, started, finished: new Date().toISOString(),
}, null, 2)}\n`);
const faults = Object.values(files).flat().filter((r) => r.app_error).length;
console.log(`g4_collect: ${Object.entries(rows).map(([n, k]) => `${n} ${k}`).join(', ')}${BREAK ? ` (broken on purpose: ${BREAK})` : ''}`
  + `${faults ? `. ${faults} with an error of the app` : ''}`);
process.exit(0);
