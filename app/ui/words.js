/**
 * Writing a word to one person, and the last ones that came: on Party for a
 * player, at the side of the desk for the DM. core/words.js says who reads what.
 */

import { el, getState, toast } from '../core/store.js';
import { scene } from './art.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { LONG, forMe, namesOf, people, send } from '../core/words.js';
import { askSheet } from './kit.js';

const mine = () => (session.isDm() ? null : (session.me()?.characterIds || []).includes(getState().characterId) ? getState().characterId : session.me()?.characterIds?.[0] || null);
const may = () => session.isOpen() && (session.isDm() || Boolean(mine()));

/** A sheet to write one. `to` is known when it is an answer. */
export function write(to = null) {
  if (!may()) { toast('Choose your hero first, so that the word has a writer.', 'warn'); return null; }
  const from = mine();
  const list = people(getState().characters || [], from);
  if (!list.length) { toast('Nobody has joined the table yet.', 'warn'); return null; }
  // Never to whoever stands first instead.
  if (to && !list.some(([id]) => id === to)) { toast('No player sits at the table with that hero now.', 'warn'); return null; }
  return askSheet('A word to somebody', (close) => {
    const who = el('select', { 'aria-label': 'To' }, list.map(([id, name]) => el('option', { value: id, selected: id === to || null }, name)));
    const says = el('textarea', { rows: '3', maxlength: String(LONG), 'aria-label': 'What you say' });
    const fine = el('p', { class: 'fine' });
    const say = () => { fine.textContent = `${session.isDm() ? 'Only they read it, and not after the table closes.' : who.value === 'dm' ? 'Only you and the DM read it.' : 'Only the two of you read it, and not after the table closes. The DM sees that you wrote, and to whom.'} It stays in the log file on the DM\'s computer.`; };
    who.addEventListener('change', say);
    say();
    const go = el('button', { type: 'button', class: 'act sheet-act', onClick: async () => {
      if (!says.value.trim()) { says.focus(); return; }
      go.disabled = true;
      try { await send(who.value, says.value.trim(), from); toast('Sent', 'ok'); close(true); } catch (err) {
        toast(`Not sent: ${err.why || err.message || err}`, 'bad');
        go.disabled = false;
      }
    } }, 'Send it');
    queueMicrotask(() => { if (to) says.focus(); });
    return [el('label', { class: 'field' }, 'To', who), says, fine, go];
  });
}

/** The last words, and the way to write one. */
export function wordsPanel() {
  const list = el('ul', { class: 'words-list' });
  const box = el('div', { class: 'words', 'data-words': '' }, list,
    el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'words:write', onClick: () => write() }, 'Write a word'));
  const fill = async () => {
    const all = await forMe().catch(() => null);
    if (!all) return;
    const heroes = getState().characters || [];
    list.replaceChildren(...(all.length ? all.slice(-4).reverse().map((e) => el('li', {}, el('strong', {}, `${namesOf(e, heroes).from}: `), e.payload.text))
      : [el('li', { class: 'muted fine art-none' }, scene('empty', 'no-words'), 'No words for you yet.')]));
  };
  fill();
  fills.add({ box, fill });
  return box;
}
const fills = new Set();
// 'pages': the stream does not know who listens, and says no more than that of a word.
live.subscribe(['events', 'pages'], () => { for (const f of [...fills]) if (f.box.isConnected) f.fill(); else fills.delete(f); });
