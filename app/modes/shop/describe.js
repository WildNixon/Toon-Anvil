/**
 * What a thing is and what it does, for whoever asks: the player with it in
 * their pack, the player at a counter, and the DM stocking a shelf or looking
 * into a hero's pack.
 *
 * A pack keeps a name and the few numbers the sheet needs. The words are in
 * the books every phone has already read, and are looked up here by that
 * name, so they are there with no network and a pack stays small. Only words
 * no book has travel with the thing: a DM's own item, and what a player wrote
 * about something they found.
 */

import { cap, el, md } from '../../core/store.js';
import { hindersNobody } from '../../core/items.js';
import { isVeiled, UNSAID } from '../../core/veil.js';
import { asPrice } from './pricing.js';
import { entriesNamed } from './magic.js';

const same = (a, b) => String(a || '').trim().toLowerCase() === String(b || '').trim().toLowerCase();

/** A plain thing by its name, or by the name it is sold under by the bundle. */
function plain(item, equipment) {
  if (!equipment) return null;
  const of = (list) => (list || []).find((x) => same(x.name, item.base || item.name)
    || same(x.bundle?.name, item.name));
  return of(equipment.weapons) || of(equipment.armor) || of(equipment.gear) || null;
}

/** The magic entry behind a thing in a pack or on a shelf, or null. */
function entry(item, items) {
  if (!items) return null;
  return entriesNamed(item.magic || item.name, items)[0] || null;
}

const lb = (w) => String(w).replace(/^([\d./ ]+)$/, '$1 lb').replace(/\.$/, '');
const dash = (v) => !v || /^-+$/.test(String(v).trim());

/**
 * { facts, text, note }. `facts` are short lines anybody can read at a
 * glance; `text` is the book's own words, or the DM's; `note` is what the
 * player wrote. Any of them may be empty: then nobody knows more. Of a veiled
 * thing it is the look: its own words and its plain base, and no book is asked
 * about its name.
 */
export function describeItem(item, { equipment = null, items = null } = {}) {
  const veiled = isVeiled(item);
  const book = veiled && !item.base ? null : plain(item, equipment);
  const magic = veiled ? null : item.kind === 'magic' || item.magical || item.rarity ? entry(item, items) : null;
  const facts = veiled ? [UNSAID] : [];
  const kind = magic?.kind || (item.kind === 'magic' ? 'Magic item' : null);
  const rarity = item.rarity || magic?.rarity;
  if (kind || rarity) facts.push([kind && [kind, magic?.qualifier && `(${magic.qualifier})`].filter(Boolean).join(' '), rarity].filter(Boolean).join(', '));
  const category = item.category || book?.category;
  if (category && !kind) facts.push(String(category).replace(/\s*\(.*\)$/, ''));
  const damage = item.damage || book?.damage;
  if (damage) facts.push(`Damage ${damage}`);
  const ac = item.ac || book?.ac;
  if (ac) facts.push(`Armor Class ${ac}${item.bonus && /^armou?r|shield/i.test(magic?.kind || '') ? `, and +${item.bonus} more` : ''}`);
  if (item.bonus && damage) facts.push(`+${item.bonus} to hit and to damage`);
  const props = item.properties || book?.properties;
  if (!dash(props)) facts.push(props);
  const mastery = item.mastery || book?.mastery;
  if (!dash(mastery)) facts.push(`Mastery: ${cap(mastery)}`);
  const strength = item.strength || book?.strength;
  const light = hindersNobody(item);
  if (!dash(strength) && !light) facts.push(`Needs ${strength}`);
  if (!light && /disadvantage/i.test(item.stealth || book?.stealth || '')) facts.push('Disadvantage on Stealth');
  const attunement = item.attunement ?? magic?.attunement;
  if (attunement) facts.push(`Needs attunement${magic?.attunementNote ? ` ${magic.attunementNote}` : ''}${item.bonus && !item.attuned && item.id ? ', and does nothing more until then' : ''}`);
  const weight = item.weight || book?.weight;
  if (!dash(weight)) facts.push(lb(weight));
  if (item.valueGp) facts.push(`Worth ${asPrice(item.valueGp * 100)}, and sells for all of it`);
  const text = [item.text, magic?.text, !magic && book?.text].find((t) => t && String(t).trim()) || '';
  return { facts, text: String(text).trim(), note: String(item.note || '').trim() };
}

/** Whether there is anything to say about it at all. */
export const hasWords = (about) => Boolean(about.facts.length || about.text || about.note);

/**
 * The words about one thing, folded away under its name. `key` tells it from
 * every other fold on the screen, so one that is open stays open when the
 * screen is drawn again. `onNote`, when given, lets the holder write their
 * own words about it. `after(text)` may give something to stand under the
 * book's words: the DM's screens put the checks of the text there.
 */
export function aboutItem(key, item, books, { onNote = null, more = [], after = null } = {}) {
  const about = describeItem(item, books || {});
  const lines = [...more, ...about.facts].filter(Boolean);
  const body = el('div', { class: 'item-about-body' });
  if (lines.length) body.append(el('p', { class: 'item-facts' }, lines.join(' · ')));
  if (about.text) body.append(el('div', { class: 'item-text', html: md(about.text) }));
  const under = about.text && after ? after(about.text) : null;
  if (under) body.append(under);
  // Read by the DM or another player, it is the holder's note and not theirs.
  if (about.note) body.append(el('p', { class: 'item-note' }, el('small', {}, onNote ? 'Your note' : 'Their note'), ' ', about.note));
  if (!lines.length && !about.text && !about.note) {
    body.append(el('p', { class: 'muted' }, onNote
      ? 'No book says what this is. Write down what you know of it.'
      : 'No book says what this is.'));
  }
  if (onNote) {
    const typed = el('textarea', { rows: '2', maxlength: '600', 'aria-label': `Your note on ${item.name}`,
      'data-keep': `${key}:note`, placeholder: 'What you know of it' }, about.note);
    body.append(el('div', { class: 'item-note-edit' }, typed,
      el('button', { type: 'button', class: 'act ghost small', onClick: () => onNote(typed.value.trim()) },
        about.note ? 'Change my note' : 'Keep my note')));
  }
  return el('details', { class: 'more item-about', 'data-keep': key, 'data-opened': 'false' },
    el('summary', {}, 'What it is', el('span', { class: 'vh' }, `: ${item.name}`)), body);
}
