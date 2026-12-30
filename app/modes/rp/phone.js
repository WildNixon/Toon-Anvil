/**
 * Roleplay on a phone: what is still open, newest first, and six buttons for what just
 * happened. A press on something open settles it, in a sheet with the way that fits it.
 * The people a hero knows, and what is settled, are pages behind two rows under the list.
 *
 * rp.js holds the forms and every write. They are handed over as `parts`.
 */

import { el, getState } from '../../core/store.js';
import { scene } from '../../ui/art.js';
import { doors, frame, liveSheet, openPage, pageOf, pageTop, sheetToo } from '../../ui/frame.js';
import { storySwitch } from '../chronicle/phone.js';
import { endRow, mark, plate, THREAD_MARK } from '../chronicle/marks.js';
import { ownHero } from '../chronicle/readers.js';

/** Nothing to press: it is over when the DM says so, or makes a quest of it. */
const rumour = (t) => liveSheet('A rumour', () => [el('p', { class: 's-whole' }, t.payload?.what || t.summary), el('p', { class: 'fine' }, 'It is over when the DM says so.')]);

const lead = (id, words, sub, p) => el('li', {}, el('button', { type: 'button', class: 'f-row', 'data-door': id, 'data-keep': `door:${id}`, onClick: () => openPage('rp', id, p.redraw) },
  el('span', { class: 'f-row-words' }, el('strong', {}, words), el('small', {}, sub)), el('span', { class: 'f-row-side', 'aria-hidden': 'true' }, '\u203a')));

function hub(p) {
  const { threads, over, people } = p;
  // Another player's hero may be looked at, and is not written for.
  const may = !getState().characterId || Boolean(ownHero());
  const press = (t) => (t.kind === 'rumour' ? () => rumour(t) : may ? () => p.settle(t) : null);
  return frame('role', { label: 'Roleplay',
    top: [el('h2', { class: 'f-title' }, 'Story'), storySwitch()],
    look: [el('h3', { class: 'f-head' }, 'Loose ends ', el('small', {}, threads.length ? `${threads.length} open${may ? '. Tap one to settle it' : ''}` : 'Nothing open')),
      threads.length ? el('ul', { class: 'f-rows', 'data-threads': '' }, threads.map((t) => endRow(t, press(t))))
        : el('p', { class: 'fine s-lead' }, 'A promise, a secret, a quest or somebody new: write it down below, and it stays here until it is settled.'),
      el('ul', { class: 'f-rows s-leads' },
        lead('people', 'People', people.length ? `${people.length} you know. Newest: ${people[0].name}` : 'Nobody yet', p),
        lead('past', 'Settled and recent', over.length ? `${over.length} settled` : 'Nothing settled yet', p))],
    act: may ? [el('h3', { class: 'f-head s-ask' }, 'What just happened?'),
      doors(p.beats.map(([type, label, onClick]) => el('button', { type: 'button', class: 'f-door', 'data-door': type, 'aria-haspopup': 'dialog', 'data-keep': `door:${type}`, onClick }, mark(type, { size: 22 }), label)))]
      : el('p', { class: 'fine s-other' }, 'Only the player of this hero writes here. You can read it.'),
  });
}

const doneRow = (t, day) => el('li', {}, el('div', { class: 'f-row' }, plate(THREAD_MARK[t.kind], t.kind),
  el('span', { class: 'f-row-words' }, el('span', { class: 's-said' }, t.words[0]), el('small', {}, el('b', { class: t.bad ? 'is-bad' : 'is-ok' }, t.end), ` ${[t.words[1], day(t.ts)].filter(Boolean).join(', ')}`))));

const PAGES = {
  people: ['People', (p) => el('div', { class: 's-page' }, p.npcPanel())],
  past: ['Settled and recent', (p) => [el('h3', { class: 'f-head s-session' }, p.over.length ? `${p.over.length} settled` : 'Nothing settled yet'),
    p.over.length ? el('ul', { class: 'f-rows is-over' }, p.over.map((t) => doneRow(t, p.day))) : el('div', { class: 'art-none s-none' }, scene('empty', 'no-record'), el('p', { class: 'fine' }, 'What you settle is kept here.')),
    el('div', { class: 's-page' }, p.beatsPanel())]],
};

export function rolePhone(p) {
  const id = pageOf('rp');
  queueMicrotask(sheetToo);
  if (!PAGES[id]) return hub(p);
  const [title, body] = PAGES[id];
  return frame(`rp:${id}`, { label: title, top: pageTop('rp', 'Story', title, p.redraw), look: body(p) });
}
