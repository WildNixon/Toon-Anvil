/**
 * A thing that keeps its words back until the DM says what it is.
 *
 * What it truly is stands in one place, the DM's drawer (modes/dm/drawer.js),
 * and the server sends that to no player. Every player reads every hero's
 * pack, so what lies there is only its look: the name and words the DM gave
 * it, the plain base anybody could see, and `veil`, a random token that says
 * to the DM which record it belongs to.
 *
 * The entry in the pack is built out of the look. It is never the thing with
 * some of its fields taken off: a field somebody adds next year would tell.
 *
 * Everything here is pure: records go in, new ones come out.
 */

import { slug } from './rules2024.js';
import { stampDay } from './campaign.js';

/** Under every veiled thing, wherever it is shown. */
export const UNSAID = 'Nobody has said what this is';

/** All that a veiled entry may have. VEIL_KEYS in tools/table.py is the same list: the server takes off the rest. */
export const VEIL_KEYS = ['id', 'name', 'kind', 'qty', 'category', 'weight', 'damage', 'properties', 'mastery', 'ac',
  'strength', 'stealth', 'base', 'equipped', 'costCp', 'text', 'note', 'veil'];

const isText = (v) => typeof v === 'string' && v !== '';

/** Has nobody said yet what this thing in a pack is? */
export const isVeiled = (item) => isText(item?.veil);

/** Is there anything to keep back? A plain rope has nothing. */
export const canVeil = (thing) => Boolean(thing) && (thing.kind === 'magic' || thing.magical === true
  || isText(thing.rarity) || isText(thing.text)
  || (Array.isArray(thing.effects) && thing.effects.length > 0));

const trimmed = (v) => (typeof v === 'string' ? v.trim() : '');

/** The most a look can be worth, in copper: a million gold pieces. */
const WORTH_MOST = 100000000;
const isWorth = (cp) => Number.isInteger(cp) && cp >= 0 && cp <= WORTH_MOST;

/**
 * What the players are told, as it is kept. `worthCp` is what it looks to be
 * worth, when the DM said so: a shop pays half of it, as of anything.
 */
export const tidyCover = (cover) => ({
  name: trimmed(cover?.name).replace(/\s+/g, ' '),
  text: trimmed(cover?.text),
  ...(isWorth(cover?.worthCp) ? { worthCp: cover.worthCp } : {}),
});

const NAME_LONG = 80;
const TEXT_LONG = 600;

/** A line for each thing that can be wrong with a cover, for the screen. */
export const COVER_WORDS = {
  plain: 'There is nothing to keep back: it is a plain thing.',
  name: `Give it a name of 1 to ${NAME_LONG} letters, one with a letter from A to Z or a number in it.`,
  text: `The words can be ${TEXT_LONG} letters long at most.`,
  tells: 'This tells what it is: its true name stands in it.',
  worth: 'What it looks to be worth is 0 to 1,000,000 GP, with nothing smaller than a copper piece.',
};

/** Every code that holds for this cover over this thing, in the order of COVER_WORDS. */
export function coverProblems(thing, cover) {
  const { name, text } = tidyCover(cover);
  const out = [];
  if (!canVeil(thing)) out.push('plain');
  if (name.length > NAME_LONG || !slug(name)) out.push('name');
  if (!['string', 'undefined'].includes(typeof (cover?.text ?? undefined)) || text.length > TEXT_LONG) out.push('text');
  const said = [name, text].map((v) => `-${slug(v)}-`);
  const true_ = [thing?.name, thing?.magic].filter((v) => typeof v === 'string').map(slug).filter(Boolean);
  if (true_.some((s) => said.some((v) => v.includes(`-${s}-`)))) out.push('tells');
  if (!isWorth(cover?.worthCp ?? 0)) out.push('worth');
  return out;
}

/** What of its plain base a look has, for anybody who sees it knows as much. */
const OF_BASE = ['kind', 'category', 'weight', 'damage', 'properties', 'mastery', 'ac'];
/** The book writes "--" in these where the armour asks nothing. */
const ASKS = ['strength', 'stealth'];

/** An id for an entry of a pack. */
export const newId = () => `it-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 9)}`;

/** The entry that goes into a pack in the thing's place. `equipment` is the book of plain things. */
export function veiledEntry(thing, cover, equipment, token) {
  const { name, text, worthCp } = tidyCover(cover);
  const named = (list) => (isText(thing?.base) ? (list || []).find((b) => b.name === thing.base) : null);
  const weapon = named(equipment?.weapons);
  const plain = weapon || named(equipment?.armor);
  const out = { id: newId(), name, kind: 'gear', qty: 1, equipped: false, costCp: worthCp ?? 0, veil: token };
  if (text) out.text = text;
  if (!plain) return out;
  for (const k of OF_BASE) if (plain[k] !== undefined && plain[k] !== null) out[k] = plain[k];
  if (!weapon) for (const k of ASKS) if (isText(plain[k]) && !/^-+$/.test(plain[k].trim())) out[k] = plain[k];
  return { ...out, base: plain.name, costCp: worthCp ?? (plain.costCp || 0) };
}

/** What stays of the look once it is told, and what a drawer's thing never has. */
function told(entry, thing) {
  const { veil, attuned, charges, note, ...truth } = structuredClone(thing);
  return { ...truth, id: entry.id,
    qty: Number.isInteger(entry.qty) && entry.qty >= 1 ? entry.qty : 1,
    equipped: entry.equipped === true,
    ...(isText(entry.note) ? { note: entry.note } : {}) };
}

/**
 * Turn every entry of this pack that holds the record's token into the thing,
 * in its place. `character` is a hero or the party chest. `said` is the pack
 * ids that changed; when it is empty, the very same character comes back.
 */
export function sayWhatItIs(character, record) {
  const pack = character?.inventory;
  const said = [];
  if (!Array.isArray(pack) || !isText(record?.veil) || !record.thing
    || !['veiled', 'known'].includes(record.state)) return { character, said };
  const inventory = pack.map((it) => {
    if (it?.veil !== record.veil) return it;
    said.push(it.id);
    return told(it, record.thing);
  });
  return said.length ? { character: { ...character, inventory }, said } : { character, said };
}

/** The Story's line that joins the two names. A campaign whose day is no whole number gives it no day. */
export const itemKnownEvent = (characterId, record, campaign) => ({
  type: 'item_known',
  characterId: characterId ?? null,
  payload: stampDay({ was: record.cover?.name ?? null, item: record.thing.name },
    Number.isInteger(campaign?.day) ? campaign : null),
});
