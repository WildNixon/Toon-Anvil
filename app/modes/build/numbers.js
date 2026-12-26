/** The numbers of the hero at the foot of Build, and what the last change did to them. */

import { el, sign } from '../../core/store.js';
import { changesOf, lastMove, movedLine, sheet, takeBack, theDraft } from './bench.js';

const FRESH = 2500;           // how long a number that moved is marked, in ms

export function numbersBar(ch, { locked = false } = {}) {
  const { derived: d } = sheet();
  if (!d) return null;
  const move = lastMove(ch.id);
  const age = move ? Date.now() - move.at : FRESH;
  const moved = new Map((move?.rows || []).map((r) => [r.key, r]));
  const bar = el('section', { class: 'numbers', 'aria-label': 'The numbers of this hero' });

  const tiles = el('div', { class: 'numbers-row' });
  const add = (key, short, full, value) => {
    const row = moved.get(key);
    const tile = el('div', { class: `number${row && age < FRESH ? ' is-new' : ''}`, title: row ? `${full}: ${row.from} to ${row.to}` : full },
      el('span', { class: 'number-name' }, short), el('strong', {}, String(value)));
    // It is drawn again while it fades. Go on from there and not from the start.
    if (age < FRESH) tile.style.setProperty('--since', `${-age}ms`);
    tiles.append(tile);
  };
  add('ac', 'AC', 'Armour class', d.ac);
  add('hp', 'HP', 'Hit points', d.hp.max);
  add('initiative', 'Init', 'Initiative', sign(d.initiative));
  add('pb', 'Prof', 'Proficiency', sign(d.proficiencyBonus));
  add('passive', 'Perc', 'Passive Perception', d.passivePerception);
  add('speed:walk', 'Speed', 'Speed in feet', d.speeds.walk);
  if (d.spellcasting) add('dc', 'DC', 'Spell save DC', d.spellcasting.saveDc);
  bar.append(tiles);

  const back = theDraft() || locked ? null : changesOf(ch.id)[0];
  if (move || back) {
    const line = el('div', { class: 'numbers-line' });
    if (move?.rows.length > 4) {
      line.append(el('details', { class: 'numbers-moved', 'data-keep': 'build:moved' },
        el('summary', {}, move.words),
        el('ul', {}, move.rows.map((r) => el('li', {}, movedLine(r))))));
    } else line.append(el('span', { class: 'numbers-moved' }, move ? move.words : ''));
    if (back) {
      line.append(el('button', { type: 'button', class: 'act ghost small', title: back.words, 'aria-label': `Take back: ${back.words}`,
        onClick: () => takeBack(back) }, 'Take back'));
    }
    bar.append(line);
  }
  return bar;
}
