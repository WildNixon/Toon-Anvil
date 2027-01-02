/**
 * The arena on a player's screen: the living map with the squares of the fight (core/grid.js), for a phone and a wide screen.
 *
 * It draws what it was sent: a part of the place the players have not seen comes as empty squares, and nobody who stands
 * there has a square. A tap on a foe aims at it. In the player's own turn a tap on a square asks how far that is, and
 * the button sends it to the DM's page, which moves them. No move is refused here for want of feet.
 */

import { el, getState, toast } from '../../core/store.js';
import { AIRS, boardOf, isPlaced, kindAt, levelAt, reach, wayTo } from '../../core/grid.js';
import { arenaPicture, markOf, rowAt, squareAt } from '../../core/arena-view.js';
import { log } from '../../core/events.js';
import { speedNow } from '../../core/arena.js';
import { classOf } from '../../ui/classes.js';
import { liveSheet } from '../../ui/frame.js';
import { loadSheet } from '../../ui/kit.js';

let make = null;              // what draws it, fetched when the first arena comes
let asks = null;
const views = {};             // one for the screen and one for the large sheet: each goes on from where it was
let to = null;                // { fight, turn, sq, feet, way }: where the player thinks of going
let sent = null;              // the turn and the square that is on its way to the DM
const heroOf = (c) => (getState().characters || []).find((h) => h.id === c.characterId) || null;
const isHeld = (c) => c.kind === 'pc' && c.characterId === getState().characterId;
const turnOf = (fight) => `${fight.fightId}|${fight.round}|${fight.turn}`;

function fetched(redraw) {
  if (make) return true;
  asks ||= Promise.all([import('../../ui/living-map.js'), loadSheet(new URL('../../ui/living-map.css', import.meta.url).href)])
    .then(([m]) => { make = m.livingMap; redraw(); }, () => { asks = null; });
  return false;
}

/** The speeds of the hero in hand, for the way they walk. */
const goOf = (me) => { const s = getState().derived?.speeds || {}; return { climb: s.climb > 0, swim: s.swim > 0, fly: me.up > 0 }; };
/** The feet they have left this turn, as far as this screen knows. */
function feetLeft(fight, me) {
  const s = getState().derived?.speeds || {};
  const speed = me.up > 0 && s.fly > 0 ? s.fly : s.walk;
  return Number.isFinite(speed) ? Math.max(0, speedNow(speed) - (me.walked || 0)) : null;
}

/** The hero who may walk now: the one in hand, in their own turn, on the board. */
function walker(fight) {
  const c = fight.started ? (fight.combatants || [])[fight.turn] : null;
  return c && isHeld(c) && isPlaced(c) && getState().derived ? c : null;
}

/** What the player may say of a square they tapped. */
function think(fight, sq) {
  const me = walker(fight);
  const b = boardOf(fight);
  if (!me) return;
  const far = reach(b, fight.combatants, me.id, { ...goOf(me), rough: fight.arena.rough === true });
  const at = far.get(String(sq));
  to = { turn: turnOf(fight), sq, feet: at?.free && at.cost ? at.cost : null, way: at ? wayTo(far, sq) : [] };
}

/** The line over the map: where they think of going, and the button. Null when there is none. */
function goLine(fight, redraw) {
  const me = walker(fight);
  if (!me || to?.turn !== turnOf(fight)) return null;
  const b = boardOf(fight);
  const k = kindAt(b, ...to.sq);
  const up = (levelAt(b, ...to.sq) - levelAt(b, ...me.sq)) * 5;
  const left = feetLeft(fight, me);
  const over = to.feet !== null && left !== null && to.feet > left;
  const words = to.feet === null ? 'There is no way to that square.'
    : `${to.feet} feet to walk${over ? `, and you have ${left}: a Dash, or ask the DM` : ''}.${k.id === 'floor' ? '' : ` ${k.name}.`}${up ? ` ${Math.abs(up)} feet ${up > 0 ? 'higher' : 'lower'}.` : ''}`;
  return el('div', { class: 'arena-go', role: 'group', 'aria-label': 'Walk there' }, el('span', { role: 'status' }, words),
    to.feet === null ? null : el('button', { type: 'button', class: 'act small', 'data-keep': 'arena:go', 'data-press': `go|${to.turn}|${to.sq}`, disabled: sent === `${to.turn}|${to.sq}`, onClick: async () => {
      const mine = `${to.turn}|${to.sq}`;
      const step = { to: [...to.sq], feet: to.feet, who: me.name };
      sent = mine;
      redraw();
      try {
        await log('stepped', step, { characterId: me.characterId });
        toast('The DM\u2019s screen moves you', 'ok');
        to = null;
      } catch (err) { toast(`Not sent: ${err.why || err.message || err}. Say it out loud.`, 'bad'); }
      sent = null;
      redraw();
    } }, 'Walk there'),
    el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'arena:no', onClick: () => { to = null; redraw(); } }, 'No'));
}

/** One map: `where` is 'here' or 'large'. */
function mapOf(where, fight, { onPick, redraw }) {
  const view = views[where] ||= { on: null, map: make({ follow: true, label: 'The arena', keys: where === 'large', only: (t) => ['hero', 'foe', 'person'].includes(t.kind), mine: (t) => Boolean(t.hero && t.hero === getState().characterId),
    onPick: (mark, at) => view.on(mark, at), onEnter: (at) => view.on(null, at) }) };
  view.on = (mark, at) => {
    const row = mark && rowAt(fight, mark);
    if (row) { to = null; onPick(row); return; }
    think(fight, squareAt(at));
    redraw();
  };
  const me = (fight.combatants || []).find((c) => isHeld(c) && isPlaced(c)) || null;
  const marks = [];
  const walks = walker(fight);
  if (walks) {
    const left = feetLeft(fight, walks);
    if (left) marks.push({ as: 'reach', squares: [...reach(boardOf(fight), fight.combatants, walks.id, { ...goOf(walks), rough: fight.arena.rough === true }, left).values()].filter((x) => x.free && x.cost).map((x) => x.sq) });
    if (to?.turn === turnOf(fight)) marks.push({ as: 'way', squares: to.way.slice(0, -1) }, { as: 'to', squares: [to.sq] });
  }
  view.map.draw(arenaPicture(fight, { clsOf: (c) => classOf(heroOf(c)) || '', look: me, across: matchMedia('(min-width: 981px)').matches ? 26 : 15, marks }));
  return view.map.node;
}

/** What fills the air, for the line over the map. */
const airLine = (b) => { const on = (b.air || []).map((id) => AIRS[id]).filter(Boolean); return on.length ? el('p', { class: 'arena-air', title: on.map((a) => a.says).join(' ') }, on.map((a) => a.name).join(', ')) : null; };

/**
 * The arena, or null while it is being fetched and where there is none. `aim`: the foe that is aimed at, `onPick(row)` a tap on
 * somebody, and `chip(row)` what the list over the map says of each.
 */
export function arenaBox(fight, { aim = null, onPick, redraw, chip }) {
  const b = boardOf(fight);
  if (!b || !fetched(redraw)) return null;
  const list = fight.combatants || [];
  const inside = (where) => [mapOf(where, fight, { onPick, redraw }), goLine(fight, redraw)];
  const here = inside('here');
  views.here.map.pick(aim ? markOf(aim) : null);
  return el('div', { class: 'arena-box' }, here[0],
    el('ul', { class: 'arena-who', 'aria-label': 'Who is in the fight' }, [...list].sort((x, y) => (x.side === 'enemy' ? 0 : 1) - (y.side === 'enemy' ? 0 : 1)).map((c) => el('li', {}, chip(c)))),
    airLine(b), here[1],
    el('button', { type: 'button', class: 'arena-large', 'data-keep': 'arena:large', 'aria-haspopup': 'dialog', onClick: () => {
      liveSheet('The arena', () => { const now = mapOf('large', fightNow || fight, { onPick, redraw }); return [el('div', { class: 'arena-sheet' }, now), goLine(fightNow || fight, redraw)]; });
    } }, 'Larger'));
}
// The large sheet is drawn again with the screen, and then the fight is another one than when it was opened.
let fightNow = null;
export const arenaNow = (fight) => { fightNow = fight; };
