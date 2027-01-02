/**
 * The arena as a picture for ui/living-map.js: the map under it, its squares, and who stands on them.
 * It draws out of the fight as it was sent, on the DM's desk, on a phone and for the big screen alike, and it
 * knows nothing of what is hidden: that has left the fight before it gets here.
 */

import { isFallen } from './arena.js';
import { SQ, boardOf, isHid, isPlaced, middleOf, wideOf } from './grid.js';

/** The name a row goes by on the map: letters and digits, as tools/castboard.py lets through. */
export const markOf = (id) => `m${String(id).toLowerCase().replace(/[^a-z0-9]/g, '')}`;
/** The row of the fight that a press on the map was for, or null. */
export const rowAt = (fight, mark) => (fight.combatants || []).find((c) => markOf(c.id) === mark) || null;
export const squareAt = ([x, y]) => [Math.floor(x / SQ), Math.floor(y / SQ)];

/** The fight without what the players have not seen of the board, as tools/table.py sends it. For a picture that the DM's page makes for them. */
export function asSeen(fight) {
  const b = boardOf(fight);
  if (!b?.hid) return fight;
  const { hid, ...rest } = b;
  const gone = (i) => hid[i] === '1';
  return { ...fight, arena: { ...fight.arena, board: { ...rest, cells: Array.from(b.cells, (c, i) => (gone(i) ? ' ' : c)).join(''), high: Array.from(b.high, (c, i) => (gone(i) ? 'g' : c)).join('') } },
    combatants: fight.combatants.map((c) => (c.kind !== 'pc' && isPlaced(c) && isHid(b, ...c.sq) ? { ...c, sq: null } : c)) };
}

/** What the air and the light of the place look like. What the DM changes on the board is seen on the map. */
function weather(map, air) {
  const has = (x) => air.includes(x);
  return { light: has('dark') ? 'dark' : has('dim') ? (map.light === 'dusk' ? 'dusk' : 'night') : map.light === 'dark' || map.light === 'night' ? 'lamps' : map.light,
    sky: has('wet') ? (map.sky === 'snow' || map.ground === 'snow' ? 'snow' : has('wind') ? 'storm' : 'rain') : has('fog') ? 'fog' : has('ash') ? 'ash' : has('wind') ? 'leaves' : 'none' };
}

/**
 * The picture, or null when the fight has no board. `map`: the one to draw, when it is not the players'.
 * `clsOf(row)`: the class of a hero. `look`: the row to go to, and `marks`: squares to colour, [{ as, squares }].
 */
export function arenaPicture(fight, { map = fight.arena?.map, clsOf = () => '', look = null, across = 15, marks = [], hid = '' } = {}) {
  const b = boardOf(fight);
  if (!b) return null;
  const rows = fight.combatants || [];
  const up = fight.started ? rows[fight.turn || 0] : null;
  const bare = { kind: 'scene', title: '', ground: 'stone', light: 'day', sky: 'none', rooms: [], ways: [], decor: [], things: [], fx: [] };
  const under = map && typeof map === 'object' ? { ...bare, ...map } : bare;
  const people = rows.filter(isPlaced).map((c) => {
    const [x, y] = middleOf(c).map((v) => Math.round(v * SQ));
    const kind = c.kind === 'pc' ? 'hero' : c.side === 'enemy' ? 'foe' : 'person';
    const cls = c.kind === 'pc' ? clsOf(c) : '';
    return { id: markOf(c.id), kind, draw: kind, label: `${c.name}${c.up > 0 ? `, ${c.up} ft up` : ''}`, x, y, big: 0.64 * wideOf(c), does: 'still',
      ...(c.kind === 'pc' && c.characterId ? { hero: c.characterId } : {}), ...(cls ? { cls } : {}), ...(isFallen(c) ? { fallen: true } : {}), ...(c === up ? { now: true } : {}), ...(c.up > 0 ? { up: c.up } : {}) };
  });
  const at = look && isPlaced(look) ? middleOf(look).map((v) => Math.round(v * SQ)) : null;
  return { ...under, ...weather(under, b.air || []), box: [0, 0, b.w * SQ, b.h * SQ], rooms: under.rooms || [], lands: [], roads: [], say: null, playing: false,
    things: [...(under.things || []), ...people], grid: { w: b.w, h: b.h, cells: b.cells, high: b.high }, marks, ...(hid ? { hid } : {}), look: at ? { x: at[0], y: at[1], w: across * SQ } : null };
}
