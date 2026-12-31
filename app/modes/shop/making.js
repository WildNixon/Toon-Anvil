/**
 * A made item: a plain base, one or two properties and a quirk, with the name,
 * the rarity and the price they come to.
 *
 * Only the DM's desk reads this file. Nothing a player's screen loads may
 * import it. All of it is worked out from a recipe and the books, with no
 * screen and nothing saved: `books` is what smithy() in magic.js gives.
 *
 * A recipe is { base, properties: [{ id, type? }], quirk: { id } or { words }, name? }.
 */

import { dataFile } from '../../core/db.js';
import { seededRng } from '../../core/rng.js';
import { slug } from '../../core/rules2024.js';
import { madePrice } from './stock.js';

/** The worn bases, the properties and the quirks. Lost for good, it is empty, and the desk says so. */
export const MAKING = await dataFile('made-items.json', {});

const PROPERTIES = MAKING.properties || [];
const QUIRKS = MAKING.quirks || [];
const MOST_PROPERTIES = 2;
const LONGEST_NAME = 80;
const LONGEST_QUIRK = 200;

/** The least points of each rarity, dearest first. A thing out of here is never an artifact. */
const LEAST = [[16, 'Legendary'], [8, 'Very Rare'], [4, 'Rare'], [2, 'Uncommon'], [1, 'Common']];

/** What each code of makeProblems() says beside its field. */
export const PROBLEM_WORDS = {
  base: 'Choose what it is',
  none: 'Choose what it does',
  many: 'Two properties at most',
  unknown: 'One of its properties is not in the list',
  fit: 'One of its properties does not fit a thing of this kind',
  twice: 'Those two are the same property twice. Choose another',
  type: 'Choose what damage it keeps out',
  quirk: 'Choose a quirk, or write one of up to 200 letters',
  name: 'A name is up to 80 letters, with a letter from A to Z or a number in it',
  taken: 'The books have a thing of that name. Choose another',
};

const propertyOf = (id) => PROPERTIES.find((p) => p.id === id) || null;
const tidied = (text) => (typeof text === 'string' ? text.trim().replace(/\s+/g, ' ') : '');
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const typed = (property, asked) => !property.types || property.types.includes(asked?.type);

/** The properties a recipe asks for, as [property, what was asked]: only those there are. */
const asked = (recipe) => (Array.isArray(recipe?.properties) ? recipe.properties : [])
  .map((entry) => [propertyOf(entry?.id), entry]).filter(([property]) => property);

/** Everything a thing can be made on. `row` is the book's own entry; a worn base has none. */
export function basesOf(equipment) {
  const armor = equipment?.armor || [];
  const plain = (rows, fits) => rows.map((row) => ({ id: row.id, name: row.name, fits, costCp: row.costCp || 0, row }));
  return [
    ...plain(equipment?.weapons || [], 'weapon'),
    ...plain(armor.filter((a) => a.id !== 'shield'), 'armor'),
    ...plain(armor.filter((a) => a.id === 'shield'), 'shield'),
    ...(MAKING.worn || []).map(({ id, name }) => ({ id, name, fits: 'worn', costCp: 0, row: null })),
  ];
}

const baseOf = (recipe, books) => basesOf(books?.equipment).find((b) => b.id === recipe?.base) || null;

/** What the properties add up to. One that is not in the list is nothing. */
export const pointsOf = (recipe) => asked(recipe).reduce((sum, [property]) => sum + property.points, 0);

/** The rarity of so many points, or null for none. */
export const rarityFor = (points) => LEAST.find(([least]) => points >= least)?.[1] ?? null;

/** "Fire" for {Type}, "19" for {N}. */
function filled(words, property, entry) {
  const number = property.bonus ?? property.effects?.find((e) => 'value' in e)?.value ?? '';
  return words.replaceAll('{N}', number).replaceAll('{Type}', capital(String(entry.type ?? '')));
}

/**
 * The name the thing would have: the DM's own, or one made of its parts. A
 * recipe half filled in has the name of the half that is there.
 */
export function madeName(recipe, books) {
  const own = tidied(recipe?.name);
  if (own) return own;
  const base = baseOf(recipe, books)?.name || '';
  const [first, second] = asked(recipe).filter(([property, entry]) => typed(property, entry));
  return [first && filled(first[0].front, ...first), base, second && `of ${filled(second[0].back, ...second)}`]
    .filter(Boolean).join(' ');
}

/** The quirk's words, or null when it is no quirk. One with an id goes by it. */
function quirkWords(quirk) {
  if (quirk?.id !== undefined && quirk?.id !== null) return QUIRKS.find((q) => q.id === quirk.id)?.words ?? null;
  const words = typeof quirk?.words === 'string' ? quirk.words.trim() : '';
  return words && words.length <= LONGEST_QUIRK ? words : null;
}

/** Whether a name is one of the books'. A name of the DM's own things may be used again. */
function inTheBooks(name, books) {
  const { weapons = [], armor = [], gear = [] } = books?.equipment || {};
  const id = slug(name);
  return [...weapons, ...armor, ...gear, ...(books?.items || []).filter((m) => !m.custom)].some((entry) => slug(entry.name) === id);
}

/** What is wrong with a recipe, each code once and always in this order. None: it can be made. */
export function makeProblems(recipe, books) {
  const properties = Array.isArray(recipe?.properties) ? recipe.properties : [];
  const known = asked(recipe);
  const base = baseOf(recipe, books);
  const own = tidied(recipe?.name);
  const badName = (recipe?.name ?? null) !== null
    && (typeof recipe.name !== 'string' || (own !== '' && (own.length > LONGEST_NAME || !slug(own))));
  const wrong = {
    base: !base,
    none: !properties.length,
    many: properties.length > MOST_PROPERTIES,
    unknown: known.length < properties.length,
    fit: base && known.some(([property]) => !property.fits.includes(base.fits)),
    twice: new Set(known.map(([property]) => property.family)).size < known.length,
    type: known.some(([property, entry]) => !typed(property, entry)),
    quirk: quirkWords(recipe?.quirk) === null,
    name: badName,
    // It would do what the book's thing does, and show the book's words.
    taken: !badName && own !== '' && inTheBooks(own, books),
  };
  return Object.keys(wrong).filter((code) => wrong[code]);
}

/** The book's fields that a made weapon or suit of armour keeps. The book writes "--" for none. */
const FROM_THE_BOOK = ['category', 'weight', 'damage', 'properties', 'mastery', 'ac', 'strength', 'stealth'];

/** A property's rules, with the type of damage the DM chose. New ones each time: nothing here is shared. */
const rulesOf = ([property, entry]) => (property.effects || [])
  .map((rule) => (property.types ? { ...rule, types: [entry.type] } : { ...rule }));

/** The thing a recipe makes, or null with what is wrong. */
export function makeItem(recipe, books) {
  const problems = makeProblems(recipe, books);
  if (problems.length) return { item: null, problems };
  const base = baseOf(recipe, books);
  const parts = asked(recipe);
  const rarity = rarityFor(pointsOf(recipe));
  const bonus = parts.find(([property]) => property.bonus)?.[0].bonus;
  const effects = parts.flatMap(rulesOf);
  const kept = FROM_THE_BOOK.filter((field) => base.row?.[field] !== undefined
    && !(['strength', 'stealth'].includes(field) && base.row[field] === '--'));
  return {
    item: {
      name: madeName(recipe, books),
      kind: base.row?.kind || 'magic',
      ...Object.fromEntries(kept.map((field) => [field, base.row[field]])),
      base: base.name,
      ...(bonus ? { bonus } : {}),
      rarity,
      costCp: madePrice(rarity, base.costCp),
      attunement: parts.some(([property]) => property.asks),
      magical: true,
      made: true,
      ...(effects.length ? { effects } : {}),
      text: [...parts.map((part) => filled(part[0].says, ...part)), `_Quirk._ ${quirkWords(recipe.quirk)}`].join('\n\n'),
    },
    problems,
  };
}

/** Every one or two properties that go together on this kind of thing, at this rarity when one is asked. */
function choicesFor(fits, rarity) {
  const those = PROPERTIES.filter((p) => p.fits.includes(fits));
  const pairs = those.flatMap((a) => those.filter((b) => b.family !== a.family).map((b) => [a, b]));
  const right = (list) => list.filter((some) => !rarity || rarityFor(some.reduce((sum, p) => sum + p.points, 0)) === rarity);
  return [right(those.map((p) => [p])), right(pairs)].filter((list) => list.length);
}

/**
 * A recipe by chance, the same for the same seed. `fits` and `rarity` may ask
 * for a kind and a rarity; null when no such thing can be made. It draws only
 * from what can be, so it never tries again: first the kind of thing (a
 * Shield, being only one, less often), then one property or two, so that no
 * long list crowds out a short one.
 */
export function rollRecipe({ seed = 0, fits = null, rarity = null } = {}, books = {}) {
  const bases = basesOf(books?.equipment);
  const kinds = [...new Set(bases.map((b) => b.fits))].filter((kind) => (fits === null || kind === fits) && choicesFor(kind, rarity).length);
  if (!kinds.length || !QUIRKS.length) return null;
  const rng = seededRng(`making|${seed}`);
  const kind = rng.pick(kinds.flatMap((k) => (k === 'shield' ? [k] : [k, k, k])));
  const base = rng.pick(bases.filter((b) => b.fits === kind));
  const properties = rng.pick(rng.pick(choicesFor(kind, rarity)));
  return {
    base: base.id,
    properties: properties.map((p) => (p.types ? { id: p.id, type: rng.pick(p.types) } : { id: p.id })),
    quirk: { id: rng.pick(QUIRKS).id },
  };
}
