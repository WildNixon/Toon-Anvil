/**
 * What a weapon's words mean: its mastery and its properties, each a word to
 * tap. The same piece under an attack on Play and under a weapon in the Market.
 *
 * The rules' own text, from the equipment list every phone has already read,
 * so it is there with no network. A word the rules do not know is only shown.
 */

import { cap, el, getState, repaint, selfPainting } from '../../core/store.js';
import { isPhone } from '../../ui/layers.js';

const MARK = 'data-weapon-words';
/** The one word that is open. Kept here, so a redraw finds it open still. */
let open = null;
/** A thumb that bounces is one tap: the words it opened stay open. */
const BOUNCE_MS = 450;
let last = { key: null, at: 0 };

/** The last entry of the list carries the whole weapon table behind its rule. */
const rule = (list, name) => (list || []).find((x) => x.name.toLowerCase() === name.toLowerCase())
  ?.text.split(/\n+\*\*/)[0].trim() || '';

/** [{ label, texts, mastery }], the mastery first. No texts: nobody knows what it does. */
export function weaponWords(item, equipment = getState().compendium?.equipment) {
  const { masteryProperties: masteries, weaponProperties: properties } = equipment || {};
  const mastery = String(item.mastery || '').trim();
  const out = /\w/.test(mastery)
    ? [{ label: cap(mastery), mastery: true, texts: [rule(masteries, mastery)].filter(Boolean) }] : [];
  // "Finesse, Thrown (Range 20/60)": a comma inside the brackets parts nothing.
  for (const said of String(item.properties || '').split(/,(?![^(]*\))/).map((s) => s.trim())) {
    if (!/\w/.test(said)) continue;
    const text = rule(properties, said.replace(/\s*\(.*/, ''));
    const range = text && /\(range\b/i.test(said) ? rule(properties, 'Range') : '';
    out.push({ label: said, texts: [text, range && `Range: ${range}`].filter(Boolean) });
  }
  return out;
}

function howToPractise(choices) {
  const picks = choices.filter((c) => /^weapon-mastery/.test(c.group || ''));
  if (!picks.length) return 'Weapon mastery comes with some classes, and yours is not one of them.';
  return picks.some((c) => !c.value) ? `You can still choose a weapon for it, under "${isPhone() ? 'To choose' : 'Still to choose'}".`
    : `After a long rest you can practise another weapon, ${isPhone() ? 'behind Features on Hero' : 'on the Features tab'}.`;
}

/**
 * The words of one weapon, or null when it has none. `key` tells it from every
 * other on the screen. `choices` are those of the hero who holds it: then a
 * mastery they have not practised says so, and what they can do about it.
 */
export function wordRow(key, item, choices = null) {
  const words = weaponWords(item);
  if (!words.length) return null;
  const idle = choices && !item.masteryReady;
  const id = `ww-${key.replace(/\W+/g, '-')}`;
  const said = (w) => `${w.label}${w.mastery && idle ? ' (not practised)' : ''}`;
  const row = selfPainting(MARK, () => {
    const on = words.find((w) => open === `${key}|${w.label}`);
    return [
      el('div', { class: 'weapon-words' }, words.map((w) => (w.texts.length ? el('button', {
        type: 'button', class: 'weapon-word', 'data-keep': `${id}:${w.label}`,
        'aria-expanded': String(w === on), 'aria-controls': id, 'aria-label': `${said(w)}, ${item.name}`,
        onClick: () => {
          const mine = `${key}|${w.label}`;
          const now = performance.now();
          if (last.key === mine && now - last.at < BOUNCE_MS) return;
          last = { key: mine, at: now };
          open = open === mine ? null : mine;
          repaint(MARK);
        },
      }, said(w)) : el('span', { class: 'weapon-word' }, said(w))))),
      el('div', { class: 'weapon-said', id, hidden: !on }, on && el('strong', {}, on.label),
        (on?.texts || []).map((t) => el('p', {}, t)),
        on?.mastery && idle
          && el('p', {}, `You have not practised this mastery, so it does nothing for you. ${howToPractise(choices)}`)),
    ];
  });
  row.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !open?.startsWith(`${key}|`)) return;
    e.stopPropagation();
    open = null;
    repaint(MARK);
  });
  return row;
}
