/**
 * A spell of a book on its way into the library, for "Add all to the library". "Keep all spells" takes the names of the classes from here.
 *
 * How a spell works stands on no page, so it is read out of its words, as the
 * spell maker does it (core/spellread.js). What was read that way is marked to be
 * looked over, and the DM changes it there. Everything the page itself gave stays
 * as the reader of PDFs took it.
 */
import { recordForm, sourceLine } from '../core/spellread.js';
import { nameKey, oneSubclass } from '../core/rules2024.js';
import { recordOf, spellProblems } from '../core/spellwork.js';

const flat = (s) => String(s).trim().toLowerCase();

/**
 * The classes by the names the app has for them: "Wizards" is the Wizard. A
 * spell for one subclass is kept as "Cleric: Life Domain", and only who has that
 * subclass may take it. `subs` are the subclasses that are here, as
 * { class: 'Cleric', name: 'Life Domain' }; a book writes "Life Domain", "Cleric
 * (Life Domain)", "Life Domain Cleric" or "Cleric: Life Domain".
 * → { classes, odd: [what is no class here, as the book has it] }
 */
export function plainClasses(said, known, subs = []) {
  const names = new Map(known.map((n) => [flat(n), n]));
  const bare = (s) => nameKey(String(s).replace(/^\s*the\s+/i, ''));
  const ofSub = (raw) => {
    const two = oneSubclass(raw) || (([, a, b] = []) => a && { class: a, subclass: b })(/^(.+?)\s*\((.+)\)\s*$/.exec(raw) || undefined);
    const inClass = (s, name) => [bare(s.class), `${bare(s.class)}s`].includes(bare(name));
    return subs.filter((s) => (two ? inClass(s, two.class) && bare(s.name) === bare(two.subclass)
      : [bare(s.name), `${bare(s.name)}-${bare(s.class)}`, `${bare(s.class)}-${bare(s.name)}`].includes(bare(raw))));
  };
  const classes = new Set();
  const odd = new Set();
  for (const raw of Array.isArray(said) ? said : []) {
    const at = flat(raw).replace(/^the /, '');
    if (!at) continue;
    const name = names.get(at) || names.get(at.replace(/s$/, ''));
    const its = name ? [] : ofSub(String(raw).trim());
    if (name) classes.add(name);
    else if (its.length) its.forEach((s) => classes.add(`${s.class}: ${s.name}`));
    else odd.add(String(raw).trim());
  }
  return { classes: [...classes], odd: [...odd] };
}

// A spell that has one of these in its words, and no numbers of its own after the reading, was not understood.
const ROLLS = /\b\d+d\d+\b|\bsaving\s+throw|\b(?:strength|dexterity|constitution|intelligence|wisdom|charisma)\s+save\b|\bspell\s+attack|\bmakes?\s+an?\s[^.]{0,30}attack/i;
export const asksForARoll = (text) => ROLLS.test(String(text || ''));

/**
 * The record as it is kept. → { record, works }: `works` is 'numbers' when they were read out of its words, 'words' when it has
 * none to read, and 'unsure' when its words ask for a roll that the app could not make sense of. The last two are cast as their words.
 */
export function spellForLibrary(from, missing, classes) {
  const record = { ...from, classes, source: sourceLine(from.source) || null };
  let read = null;
  try { read = recordOf(recordForm(record, missing)); } catch { /* its words beat the reader */ }
  const made = read?.how && !read.how.words ? { ...record, how: read.how, ...(read.materials ? { materials: read.materials } : {}), look: read.look } : null;
  // What the page itself lacks is said elsewhere. Numbers that do not hold together are not kept.
  const before = new Set(spellProblems(record).map((p) => p.say));
  if (made && spellProblems(made).every((p) => before.has(p.say))) return { record: made, works: 'numbers' };
  return { record, works: asksForARoll(record.text) ? 'unsure' : 'words' };
}
