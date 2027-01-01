/**
 * A spell wherever it is named: the name is a button, and it opens the one card.
 * A player who can cast it has Cast on it. The conditions the spell speaks of
 * open in place, each with what it does.
 */

import { el, getState, md, toast } from '../core/store.js';
import { compendium, compendiumWithCustom } from '../core/db.js';
import { commandsOf } from '../core/commands.js';
import { CONDITIONS } from '../core/rules2024.js';
import * as session from '../core/session.js';
import { showSheet } from './kit.js';

/** The conditions its words name: "has the Restrained condition", "Blinded and Deafened conditions". */
export function conditionsIn(spell) {
  const text = `${spell?.text || ''} ${spell?.higherLevel || ''}`.replace(/[_*]/g, '');
  return CONDITIONS.filter((c) => new RegExp(`\\b${c}\\b(?=[^.]{0,60}\\bconditions?\\b)`).test(text));
}

/** They, each to open where it stands. Null when there is none. */
export function conditionLinks(spell) {
  const names = conditionsIn(spell);
  if (!names.length) return null;
  return el('div', { class: 'spell-conds', role: 'group', 'aria-label': 'Conditions in it' }, names.map((name) => {
    const words = el('div');
    const one = el('details', { class: 'spell-cond' }, el('summary', {}, name), words);
    let here = false;
    one.addEventListener('toggle', () => {
      if (!one.open || here) return;
      compendium('conditions').then((all) => {
        here = true;
        const c = all.find((x) => x.name === name);
        words.replaceChildren(el('div', { html: md(c?.text || 'The book here has no words for it.') }));
      }, () => { words.replaceChildren(el('p', { class: 'fine' }, 'Could not be read. Close it and press again.')); });
    });
    return one;
  }));
}

/** All of a spell to read, with nothing to press but its conditions. */
export async function readSpell(spell) {
  const { spellFacts } = await import('./forecast.js');
  return showSheet(spell.name, () => [spellFacts(spell), conditionLinks(spell), el('div', { html: md(spell.text || 'No text came with this spell.') }),
    spell.higherLevel ? el('div', { html: md(`_At higher levels:_ ${spell.higherLevel}`) }) : null].filter(Boolean));
}

/** The card of a spell by its name. */
export async function openNamed(name) {
  const said = String(name || '').toLowerCase();
  const spell = (await compendiumWithCustom('spells')).find((s) => s.name.toLowerCase() === said || s.id === said);
  if (!spell) { toast(`${name} is in no book here`, 'info'); return; }
  const { derived: d } = getState();
  if (d && !session.isDm()) {
    const [{ hands, readyToRoll }, { openSpell }, { liveRecord }] = await Promise.all([import('../modes/sheet/sheet.js'), import('./commands.js'), import('./components/liveside.js')]);
    await readyToRoll();
    const c = commandsOf(d, hands.spells(d)).find((x) => x.kind === 'spell' && x.spell.id === spell.id);
    if (c) { await openSpell(c, { d, does: hands, fight: liveRecord()?.started ? liveRecord() : null, redraw: () => {} }); return; }
  }
  await readSpell(spell);
}

/** The name as that button. */
export const spellLink = (name, key = '') => el('button', { type: 'button', class: 'spell-link', 'data-keep': `spell-link:${key}:${name}`, 'aria-haspopup': 'dialog',
  onClick: () => openNamed(name).catch((err) => toast(`Not opened: ${err.message || err}`, 'bad')) }, String(name));
