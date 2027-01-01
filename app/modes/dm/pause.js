/**
 * Pause, Stop for tonight, and when it was last saved: at the top of every tab
 * of the DM's Screen. A pause is a word to the phones and nothing else. The
 * fight, whose turn it is and what runs out stay as they are.
 */

import { el, getState, repaint, selfPainting, toast } from '../../core/store.js';
import { lastKept, onKept } from '../../core/db.js';
import * as session from '../../core/session.js';
import { endFight, recover, state as fight } from './runner.js';
import { askAndClose } from '../lobby/close.js';
import { btn, fine } from './screen-parts.js';

const MARK = 'data-kept';
const clock = (at) => new Date(at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
/** "Saved 21:40", of today. Of another day, the day too. */
function when(at) {
  const day = new Date(at);
  return day.toDateString() === new Date().toDateString() ? clock(at) : `${day.toLocaleDateString([], { day: 'numeric', month: 'short' })}, ${clock(at)}`;
}
/** From this screen or from a phone: whichever was later, of the records this screen has read. */
const latest = (S) => Math.max(lastKept().at, ...[S.campaign, S.scene, fight, ...(getState().characters || [])].map((r) => Date.parse(r?.updatedAt || '') || 0));

function keptLine(S) {
  return selfPainting(MARK, () => {
    const at = latest(S);
    if (lastKept().lost) return [el('strong', { class: 'is-bad' }, 'The last change is not saved')];
    return [at ? `Saved ${when(at)}` : 'Nothing to save yet'];
  }, { class: 'scr-kept', title: 'Everything is saved as it happens, on the computer that runs the table. There is no button to press.' });
}
onKept(() => repaint(MARK));

async function pause(on) {
  const out = await session.setPaused(on);
  if (out?.ok) toast(on ? 'Paused. The phones say so' : 'You play on', 'ok'); else throw new Error(out?.error || 'The server said no. Try again.');
}

export function pauseRow(S) {
  if (!S.campaign) return null;
  const on = session.isOpen() && session.started();
  const held = on && session.paused();
  return el('div', { class: 'scr-pause', role: 'group', 'aria-label': 'Pause and stop' }, keptLine(S),
    on ? btn(held ? 'Paused. Go on' : 'Pause', () => S.act(() => pause(!held)), { kind: held ? 'small' : 'ghost small', pressed: held, keep: 'scr:pause' }) : null,
    on ? btn('Stop for tonight', () => S.act(() => askAndClose(S.campaign, 'screen')), { keep: 'scr:close' }) : null);
}

/** The fight of the last session, when the table closed in the middle of it: go on with it, or let it go. */
export function heldNotice(S) {
  const held = session.heldFight();
  // This screen may still have it from before the table closed.
  const here = fight.combatants.length > 0;
  if (!held || (here && fight.fightId !== held.id)) return null;
  const take = (bring) => S.act(async () => {
    const out = await session.takeHeld(bring);
    if (!out?.ok) throw new Error(out?.error || 'The server said no. Try again.');
    if (here && !bring) await endFight(); else await recover();
    if (bring) S.go('combat');
  });
  return el('section', { class: 'panel rivets scr-held', 'aria-label': 'A fight waits' }, el('p', {}, el('strong', {}, `${held.name || 'A fight'} waits at round ${held.round}. `), `${held.foes === 1 ? 'One foe stands' : `${held.foes} foes stand`}. It is as it was when you stopped.`),
    el('div', { class: 'btnrow' }, btn('Go on with the fight', () => take(true), { kind: 'small', keep: 'scr:held:bring' }), btn('Let it go', () => take(false), { keep: 'scr:held:forget' })), fine('Hit points and conditions of the heroes are those of their sheets now.'));
}
