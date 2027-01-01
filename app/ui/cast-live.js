/**
 * The map the DM shows, on a player's screen: the scene of Now is that map for as long
 * as it is shown (modes/fight/phone.js, and the sheet on a wide screen).
 *
 * When the DM presses Play, everybody who is free goes to Now. Nobody is torn from
 * what they are writing, and a fight that is on goes before: they get a card. The
 * same manners as when a fight begins (fight-begins.js).
 */

import { getState, setState, watch } from '../core/store.js';
import * as cast from '../core/cast.js';
import * as session from '../core/session.js';
import { go } from '../app.js';
import { dropKind, offer } from './cards.js';
import { busy } from './fight-begins.js';
import { loadSheet } from './kit.js';

let make = null;          // what draws it, fetched when the first map is shown
let view = null;          // one map for as long as the page is open: it goes on from where it is when Now is drawn again
let called = false;       // has this map had everybody to Now? Once is enough: a Pause and a Play do not fetch back who went on
let was;                  // what was shown last: undefined not known yet, null nothing
const player = () => session.isOpen() && !session.isDm();
const shown = () => { const now = cast.castNow(); return player() && now.on && now.picture ? now : null; };

/** The map for the scene of Now, or null while the DM shows none. */
export function castScene() {
  const now = shown();
  if (!now || !make) return null;
  view ||= make({ follow: true, label: 'The map the DM shows', mine: (t) => Boolean(t.hero && session.ownedCharacterIds()?.has(t.hero)) });
  view.draw(now.picture);
  return view.node;
}

async function fetched() {
  if (make) return true;
  try {
    const [m] = await Promise.all([import('./living-map.js'), loadSheet(new URL('./living-map.css', import.meta.url).href)]);
    make = m.livingMap;
  } catch { /* the next picture asks again */ }
  return Boolean(make);
}

async function heard() {
  if (shown() && !await fetched()) return;
  const now = shown();                 // as it is by now
  const before = was;
  // Another map, or the same one begun again: what is heard in between is the map moving.
  was = now ? `${now.picture.kind}|${now.picture.title}|${now.picture.rooms[0]?.id || now.picture.lands[0]?.id}` : null;
  if (before !== was) called = false;
  const calls = Boolean(now?.picture.playing) && !called;
  if (calls) called = true;
  if (now && view?.node.isConnected && before === was) { view.draw(now.picture); return; }
  if (Boolean(getState().cast) !== Boolean(now) || before !== was) setState({ cast: was });
  if (!now) { dropKind('cast'); return; }
  if ((before === was && !calls) || inSight()) return;
  if (getState().fight && !roomy()) return;             // Now is the fight, and has no place for a map until that is over
  if (before !== undefined && calls && !getState().fight && !busy()) go('now'); else card();
}
const inSight = () => getState().mode === 'now';
const card = () => offer({ id: 'cast', kind: 'cast', title: 'The DM shows a map.', seen: inSight, yes: { label: 'Look at it', run: () => go('now') } });
/** A wide screen has the map beside the fight (modes/sheet/sheet.js). */
const roomy = () => matchMedia('(min-width: 981px)').matches;
// The fight is over and the map still stands there: now it can be looked at.
let fought = false;
watch('fight', () => {
  const on = Boolean(getState().fight);
  if (fought && !on && shown() && make && !inSight()) card();
  fought = on;
});

export function listen() {
  cast.onCast(heard);
  cast.listen();
}
