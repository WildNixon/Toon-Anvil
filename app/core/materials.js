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
import { isVeiled } from './veil.js';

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
 * The entry a part is met with: { index, entry, worth, units }, or null. The
 * cheapest that is good enough, and one nobody knows the worth of after those.
 * A thing must be worth the price by itself, stuff as a whole heap. `units` is
 * how many of them it takes.
 */
export function findMaterial(pack, part) {
  const price = part.gp * 100;
  const n = part.n || 1;
  const good = (pack || []).flatMap((entry, index) => {
    const qty = howMany(entry || {});
    if (!qty || !fits(entry, part)) return [];
    const worth = worthOf(entry);
    if (worth === null) return qty >= (part.stuff ? 1 : n) ? [{ index, entry, worth, units: part.stuff ? 1 : n }] : [];
    if (part.stuff) return worth * qty >= price ? [{ index, entry, worth, units: Math.ceil(price / worth) }] : [];
    return worth >= price && qty >= n ? [{ index, entry, worth, units: n }] : [];
  });
  return good.sort((a, b) => (a.worth ?? Infinity) - (b.worth ?? Infinity) || a.index - b.index)[0] || null;
}

function without(pack, { index, units }) {
  const left = howMany(pack[index]) - units;
  return left > 0 ? pack.map((e, i) => (i === index ? { ...e, qty: left } : e)) : pack.filter((_, i) => i !== index);
}

/**
 * Take what a casting uses up: { pack, used: [{ name, qty }], without: [what],
 * found: [what findMaterial() said of each part] }. The pack given is not touched.
 */
export function takeMaterials(pack, parts) {
  const out = { pack: pack || [], used: [], without: [], found: [] };
  for (const part of parts) {
    const hit = findMaterial(out.pack, part);
    out.found.push(hit);
    if (!hit) out.without.push(part.what);
    else if (part.used) {
      out.used.push({ name: hit.entry.name, qty: hit.units });
      out.pack = without(out.pack, hit);
    }
  }
  return out;
}
