/**
 * The moment the DM starts a fight, on a player's phone.
 *
 * The room goes dark, both sides are named, and the phone opens the encounter
 * room behind it (modes/fight). It leaves by itself, and any tap puts it away.
 *
 * Nobody is torn from what they are writing: with words half typed, a sheet
 * open, a hero being built or a sandbox, the phone stays where it is and the
 * announcement has a button instead. A card at the foot is for them, and for
 * whoever comes later. The menu has the way back for who left the room.
 *
 * ui/cards-live.js reads the fight and calls fightNews() with it.
 */

import { el, getState, inWords, setState, watch } from '../core/store.js';
import * as session from '../core/session.js';
import * as sfx from '../core/sfx.js';
import { go, selectCharacter } from '../app.js';
import { art } from './art.js';
import { dropKind, offer } from './cards.js';
import { classOf } from './classes.js';

const ROOM = 'fight';
// Where the fight is in sight, or one press away: no card is needed there, or afterwards.
const KNOWS = [ROOM, 'now', 'sheet'];
const MS = 5200;
let was;                 // the last news: undefined not known yet, null no fight, else its id
let from = null;         // the screen they were on
export const cameFrom = () => from;

const ORDER = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth'];
const ownRows = (fight) => (fight.combatants || []).filter((c) => c.kind === 'pc' && session.ownedCharacterIds()?.has?.(c.characterId));

/** Would going there now cost them something? */
export function busy() {
  const { ephemeral, mode } = getState();
  if (ephemeral || ['build', 'settings'].includes(mode)) return true;
  if (document.querySelector('.action-sheet, dialog[open]')) return true;
  const at = document.activeElement;
  return Boolean(at?.matches?.('textarea, input:not([type=checkbox], [type=radio], [type=range]), [contenteditable=true]') && (at.value ?? at.textContent));
}

export async function enter(fight) {
  const rows = ownRows(fight);
  const { characterId, mode } = getState();
  if (mode !== ROOM) from = mode;
  if (rows.length && !rows.some((c) => c.characterId === characterId)) await selectCharacter(rows[0].characterId);
  go(ROOM);
}

/** "Goblin 1, Goblin 2" and four more would fill a phone: { Goblin: 6 } does not. */
function crowd(list) {
  const kinds = new Map();
  for (const c of list) { const name = c.name.replace(/\s+#?\d+$/, ''); kinds.set(name, (kinds.get(name) || 0) + 1); }
  const said = [...kinds].map(([name, n]) => (n > 1 ? `${name} \u00d7${n}` : name));
  return said.length > 4 ? [...said.slice(0, 3), `${said.length - 3} more`] : said;
}

export function announce(fight, { went, mine }) {
  document.querySelector('.moment-fight')?.remove();
  const list = fight.combatants || [];
  const nth = list.findIndex((c) => mine.includes(c));
  const foes = crowd(list.filter((c) => c.side === 'enemy'));
  const party = list.filter((c) => c.side !== 'enemy');
  const sword = () => art('items', 'sword', 128);
  const faces = party.map((c) => art('class', classOf((getState().characters || []).find((x) => x.id === c.characterId)), 64)).filter(Boolean).slice(0, 6);
  const wrap = el('div', { class: `moment moment-fight${went ? '' : ' is-asking'}`, role: went ? 'status' : 'alertdialog', 'aria-label': went ? null : 'A fight begins' },
    el('div', { class: 'deed-rays', 'aria-hidden': 'true' }));
  const away = () => { wrap.remove(); removeEventListener('pointerdown', away, true); };
  wrap.append(el('div', { class: 'fight-card' },
    el('div', { class: 'fight-swords', 'aria-hidden': 'true' }, sword(), sword()),
    el('div', { class: 'fight-title' }, 'A fight begins!'),
    faces.length ? el('div', { class: 'fight-faces', 'aria-hidden': 'true' }, faces) : null,
    foes.length ? el('div', { class: 'fight-foes' }, el('span', {}, 'against'), ' ', inWords(foes)) : null,
    nth >= 0 ? el('div', { class: 'fight-nth' }, nth === 0 ? 'You go first!' : `You go ${ORDER[nth] || 'later'}.`) : null,
    went ? null : el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act', onClick: () => { away(); enter(fight); } }, mine.length ? 'To the fight' : 'Watch the fight'),
      el('button', { type: 'button', class: 'act ghost', onClick: away }, 'Not now'))));
  let layer = document.getElementById('moments');
  if (!layer) { layer = el('div', { id: 'moments', 'aria-live': 'polite' }); document.body.append(layer); }
  layer.append(wrap);
  // The room plays it when it draws the first round. Where they stay, nothing else does.
  if (!went) sfx.play('fight-starts');
  // As with a deed: the tap that did something else a moment ago does not put it away, and one that does still counts.
  if (went) { setTimeout(() => { if (wrap.isConnected) addEventListener('pointerdown', away, true); }, 700); setTimeout(away, MS); }
}

/** `fight` as this seat was sent it, null when there is none, undefined when this is no player at a table. */
export function fightNews(fight) {
  const on = Boolean(fight?.started);
  if (Boolean(getState().fight) !== on) setState({ fight: on });
  const id = on ? fight.fightId || 'fight' : fight === undefined ? undefined : null;
  const before = was;
  was = id;
  if (!on) { dropKind('fight'); document.querySelector('.moment-fight')?.remove(); return; }
  const mine = ownRows(fight);
  const card = () => !KNOWS.includes(getState().mode) && offer({ id: 'fight', kind: 'fight', title: mine.length ? 'The fight is on.' : 'The party is in a fight.', seen: () => KNOWS.includes(getState().mode) || !!document.querySelector("main [data-door='fight']"),
    yes: { label: mine.length ? 'To the fight' : 'Watch it', run: () => enter(fight) } });
  // Opened, or joined, while it was on already: no fanfare for round four.
  if (before === undefined) { card(); return; }
  if (before === id) return;
  const went = mine.length > 0 && !busy();
  if (went) enter(fight).catch(() => {});
  announce(fight, { went, mine });
  if (!went) card();
}

watch('mode', () => { if (KNOWS.includes(getState().mode)) dropKind('fight'); });
