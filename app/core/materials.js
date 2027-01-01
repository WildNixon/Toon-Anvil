/**
 * The materials of a spell that cost something: which entry of a pack will do,
 * and what is gone when the spell has used it up.
 *
 * What each spell asks for is app/data/compendium/spell-materials.json, written
 * from the spell's own words. A focus never stands in for any of it.
 *
 * Nothing here refuses a casting. What is missing is said, and the table
 * decides.
 */

import { compendium } from './db.js';
import { isVeiled, newId } from './veil.js';

let book = null;

/**
 * Read the file. It is asked for as soon as a screen that casts is opened, so
 * the first casting has it; a screen may wait for it too. Lost, it is null and
 * nothing is asked about materials.
 */
export async function loadMaterials() {
  try { book = (await compendium('spell-materials')).spells; } catch { /* asked for again the next time */ }
  return book;
}
loadMaterials();

/** The parts with a price: [{ names, gem, gp, used, stuff, n, what }]. `what` is the book's words for it, its dashes as commas. */
export function materialsFor(spell) {
  // A spell somebody made says it in its own record.
  const parts = spell?.custom ? spell.materials || [] : Object.hasOwn(book || {}, spell?.id) ? book[spell.id] : [];
  return parts.map((part) => ({ gem: false, n: 1, what: String(spell.material || '').replace(/, which the spell consumes$/, '').replace(/--/g, ', '), ...part }));
}

/** Does this spell ask for a material that a pouch or a focus stands in for? One with a price is asked for by itself. */
export const needsGear = (spell, d) => /(^|[^A-Za-z])M([^A-Za-z]|$)/.test(String(spell.components || '').replace(/\(.*/s, ''))
  && !materialsFor(spell).length && !(d?.grantedSpells || []).find((s) => s.name === spell.name)?.noMaterial;
/** What is missing for it, in words, or null. `shut` when this table does not let it be cast so. */
export function gearLack(spell, d) {
  const gear = d?.castGear;
  if (!gear?.lack || !needsGear(spell, d)) return null;
  return { what: gear.lack, pass: gear.pass, shut: gear.how === 'shut' && !gear.pass, says: `Needs ${gear.lack}` };
}

const wordsOf = (name) => (String(name || '').toLowerCase().match(/[a-z]+/g) || [])
  .map((w) => (w.length >= 4 && w.endsWith('s') && !w.endsWith('ss') ? w.slice(0, -1) : w));
const isGround = (words) => words.some((w) => ['dust', 'powder', 'powdered'].includes(w));
const isMagic = (entry) => entry.kind === 'magic' || Boolean(entry.magical || entry.rarity);
const howMany = (entry) => Math.max(0, Math.floor(Number(entry.qty ?? 1)) || 0);

const PRICE = /([0-9][0-9,]*(?:\.[0-9]+)?)\s*GP(?!\p{L})/iu;

/** What one of these is worth, in copper, or null when nobody has said. */
export function worthOf(entry) {
  if (Number(entry?.valueGp) > 0) return Math.round(Number(entry.valueGp) * 100);
  // What was paid, or the book's price when it was a bargain (carry() in stock.js).
  const cost = Math.max(Number(entry?.costCp) || 0, Number(entry?.listCp) || 0);
  if (cost > 0) return cost;
  const said = PRICE.exec(String(entry?.name || ''));
  return (said && Math.floor(Number(said[1].replace(/,/g, '')) * 100 + 0.5)) || null;
}

/** Whether this is a thing the book means: not yet whether it is good enough. */
function fits(entry, part) {
  // It may be the very thing that is only shown, such as a Crystal Ball.
  if (part.used && isMagic(entry)) return false;
  // What nobody has said the name of may be a wonder: no spell eats it.
  if (part.used && isVeiled(entry)) return false;
  const words = wordsOf(entry.name);
  const has = (name) => {
    const asked = wordsOf(name);
    return (isGround(asked) || !isGround(words)) && asked.every((w) => words.includes(w));
  };
  return part.names.some(has) || Boolean(part.gem && entry.kind === 'gem' && !isGround(words));
}

/**
 * The entry a part is met with: { index, entry, worth, units, more }, or null.
 * The cheapest that is good enough by itself. When none is, several together
 * (together() below): `more` is the others, in the order of the pack, and it is
 * empty otherwise. After those, one nobody knows the worth of, always alone.
 * A thing must be worth the price by itself, stuff as a whole heap. `units` is
 * how many of them it takes.
 */
export function findMaterial(pack, part) {
  const price = part.gp * 100;
  const n = part.n || 1;
  const all = (pack || []).flatMap((entry, index) => {
    const qty = howMany(entry || {});
    return qty && fits(entry, part) ? [{ index, entry, worth: worthOf(entry), qty }] : [];
  });
  const known = all.filter((h) => h.worth !== null && (part.stuff || h.worth >= price))
    .sort((a, b) => a.worth - b.worth || a.index - b.index);
  const alone = known.find((h) => (part.stuff ? h.worth * h.qty >= price : h.qty >= n));
  if (alone) return hit(alone, part.stuff ? Math.ceil(price / alone.worth) : n);
  const [first, ...more] = together(known, part.stuff ? price : n, part.stuff ? (h) => h.worth : () => 1);
  if (first) return { ...first, more };
  const unsaid = all.find((h) => h.worth === null && h.qty >= (part.stuff ? 1 : n));
  return unsaid ? hit(unsaid, part.stuff ? 1 : n) : null;
}

const hit = ({ index, entry, worth }, units) => ({ index, entry, worth, units, more: [] });

/**
 * Several heaps that come to `asked` together, or [] when they are short. The
 * cheapest go first; then whatever could have stayed is given back, the
 * cheapest first too. `counts` is what one unit of a heap adds.
 */
function together(heaps, asked, counts) {
  let short = asked;
  const took = [];
  for (const h of heaps) {
    if (short <= 0) break;
    const units = Math.min(h.qty, Math.ceil(short / counts(h)));
    took.push({ h, units });
    short -= units * counts(h);
  }
  if (short > 0) return [];
  for (const t of took) {
    const back = Math.min(t.units, Math.floor(-short / counts(t.h)));
    t.units -= back;
    short += back * counts(t.h);
  }
  return took.filter((t) => t.units > 0).sort((a, b) => a.h.index - b.h.index)
    .map(({ h: { index, entry, worth }, units }) => ({ index, entry, worth, units }));
}

/** The pack without them, and what went: { pack, went }. */
function takeOut(pack, { index, units }) {
  const left = Math.max(0, howMany(pack[index]) - units);
  // An old pack may hold entries without an id. This one gets one, so that what went finds its heap again.
  const entry = { ...pack[index], id: pack[index].id ?? newId() };
  return { went: { ...entry, qty: (Number(entry.qty) || 1) - left },
    pack: left ? pack.map((e, i) => (i === index ? { ...entry, qty: left } : e)) : pack.filter((_, i) => i !== index) };
}

/**
 * Take what a casting uses up: { pack, used: [{ name, qty }], without: [what],
 * found: [what findMaterial() said of each part], took: [the entries that went,
 * each with how many of it as its qty] }. The pack given is not touched.
 */
export function takeMaterials(pack, parts) {
  const out = { pack: pack || [], used: [], without: [], found: [], took: [] };
  for (const part of parts) {
    const found = findMaterial(out.pack, part);
    out.found.push(found);
    if (!found) out.without.push(part.what);
    else if (part.used) {
      const heaps = [found, ...found.more];
      out.used.push(...heaps.map((h) => ({ name: h.entry.name, qty: h.units })));
      // The last of the pack first, so that no index moves under another.
      const took = [];
      for (const h of [...heaps].reverse()) {
        const { pack: rest, went } = takeOut(out.pack, h);
        out.pack = rest;
        took.unshift(went);
      }
      out.took.push(...took);
    }
  }
  return out;
}
