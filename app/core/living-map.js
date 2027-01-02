/**
 * A map of a scene that is worked out from the scene itself, and a map of the
 * world from the campaign's regions. Nobody has to draw one: every scene has its
 * map at once, with everything in its place that the scene holds.
 *
 *   sceneMap()      a page -> the map, with everything on it, the DM's secrets too
 *   worldMap()      the campaign -> the same form, with lands in the place of rooms
 *   patched()       what the DM moved, renamed, hid or added, laid over it
 *   playersSee()    THE ONLY WAY OUT. What phones and the big screen are sent is made
 *                   here out of nothing, a field at a time. Whatever is not seen is
 *                   not in it, and no id in it says what it was made of.
 *
 * The same scene gives the same map, always, on every computer. So only the DM's
 * changes are kept: `page.run.living`, and `campaign.screen.living` for the world.
 * Neither is ever sent to a player (redact_page, redact_campaign).
 *
 * What happens on a map when the DM plays it is core/map-play.js. It is drawn by
 * ui/living-map.js. Lengths are in points, 8 to a foot.
 */

import { FOOT, TRUE_PIECE, blob, dice, inside, wallOf } from './map-shape.js';
import { bare, sentences } from './checks.js';
import { longHash, partsOf } from './pages.js';
import { foesOf, layOut, roomsIn, thingsOf } from './scene-things.js';
import { chapterOf, sceneOf, sceneWith } from './screen.js';
import { placesIn, regionsOf } from './heights.js';
import { countSaid, foeLinks, forms } from './adventure.js';

const list = (x) => (Array.isArray(x) ? x : []);
const str = (x) => (typeof x === 'string' ? x : '');
const cut = (s, n) => str(s).replace(/\s+/g, ' ').trim().slice(0, n).replace(/[\uD800-\uDBFF]$/, '');     // never half a sign of two halves
const held = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const whole = (x) => Math.round(Number(x) || 0);
export const isSpot = (p) => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite);
const among = (R, all) => all[Math.floor(R() * all.length)];

/* ------------------------------------------------------------------ */
/* what there is to say with                                           */
/* ------------------------------------------------------------------ */

/** The kinds of ground. `inside`: it has walls. `grows`: what stands about by itself. */
export const GROUNDS = {
  forest: { name: 'Forest', light: 'day', grows: ['tree', 'tree', 'tree', 'bush', 'rock'], words: 'forest wood woodland grove trees? thicket glade jungle' },
  grass: { name: 'Open land', light: 'day', grows: ['bush', 'tuft', 'tuft', 'tree', 'rock'], words: 'field meadow farm hill plain road trail camp pasture valley' },
  swamp: { name: 'Swamp', light: 'dusk', grows: ['reeds', 'pool', 'tree', 'tuft'], words: 'swamp marsh bog fen mire bayou' },
  desert: { name: 'Desert', light: 'day', grows: ['rock', 'cactus', 'dune', 'dune'], words: 'desert dune sand oasis wasteland' },
  snow: { name: 'Snow and ice', light: 'day', grows: ['pine', 'pine', 'rock', 'drift'], words: 'snow ice frozen glacier tundra icy blizzard' },
  mountain: { name: 'Mountain', light: 'day', grows: ['rock', 'boulder', 'boulder', 'pine'], words: 'mountain cliff ridge peak pass ledge summit canyon ravine gorge' },
  coast: { name: 'Coast', light: 'day', grows: ['rock', 'tuft', 'palm', 'pool'], words: 'beach shore coast harbou?r dock pier island sea lagoon' },
  town: { name: 'Streets', light: 'day', grows: ['house', 'house', 'house', 'crate'], words: 'street town city village square market plaza alley bazaar' },
  grave: { name: 'Graveyard', light: 'night', grows: ['grave', 'grave', 'grave', 'tree'], words: 'graveyard cemetery graves tombstone barrow' },
  hall: { name: 'Wooden floor', inside: true, light: 'lamps', grows: ['barrel', 'crate'], words: 'tavern inn house manor room hall library kitchen cabin shop cottage study bedroom office taproom' },
  stone: { name: 'Stone floor', inside: true, light: 'dark', grows: ['rubble', 'rubble', 'pillar'], words: 'dungeon keep castle tower fortress fort prison cell corridor chamber vault guardroom ruin sewer cellar' },
  temple: { name: 'Temple', inside: true, light: 'lamps', grows: ['pillar', 'pillar', 'candles'], words: 'temple shrine chapel church cathedral sanctum monastery abbey' },
  crypt: { name: 'Crypt', inside: true, light: 'dark', grows: ['bones', 'rubble', 'bones'], words: 'crypt tomb mausoleum catacomb sepulch(?:er|re) ossuary' },
  cave: { name: 'Cave', inside: true, light: 'dark', grows: ['stalagmite', 'stalagmite', 'rock', 'mushrooms'], words: 'cave cavern grotto tunnel mine lair den burrow underdark' },
  lava: { name: 'Fire and ash', inside: true, light: 'fire', grows: ['rock', 'embers', 'stalagmite'], words: 'lava volcano magma volcanic forge furnace' },
  ship: { name: 'A ship', inside: true, light: 'day', grows: ['barrel', 'crate'], words: 'ship deck galley vessel boat airship' },
  void: { name: 'Another plane', light: 'night', grows: ['crystal', 'rock', 'crystal'], words: 'astral void plane ethereal feywild shadowfell portal dreamscape' },
};
export const LIGHTS = { day: 'Day', dusk: 'Dusk', night: 'Night', lamps: 'Lamps', dark: 'Dark', fire: 'Firelight' };
export const SKIES = { none: 'Clear', rain: 'Rain', storm: 'Storm', snow: 'Snow', fog: 'Fog', ash: 'Ash', leaves: 'Wind' };
/** What somebody does by themselves while the map is played. */
export const HABITS = { still: 'Stands still', wander: 'Wanders about', patrol: 'Walks a round', guard: 'Keeps watch', sleep: 'Sleeps', work: 'Is busy', circle: 'Circles', dance: 'Dances', drift: 'Drifts' };

/**
 * What can stand in a place, and the words that put it there: [drawing, its name,
 * the words, more]. `wall`: along the edge. `lit`: it gives light. `big`: its size.
 */
const PROPS = [
  ['fire', 'Fire', 'camp ?fires?|bonfires?|fire ?place|hearth|fire pit|(?:a|the|an) (?:(?:cheerful|roaring|warm|small|large|great|low|open|crackling|dying|blazing|cooking|smoky|merry) )?fire(?! (?:elemental|giant|mage|bolt|trap|damage|breath))|fire (?:burns|crackles|roars|blazes)', { lit: 1, big: 1.1 }],
  ['brazier', 'Brazier', 'braziers?', { lit: 1 }],
  ['torch', 'Torch', 'torch(?:es)?|lanterns?|lamps?|sconces?', { lit: 1, wall: 1 }],
  ['candles', 'Candles', 'candles?|candelabr(?:a|um)', { lit: 1 }],
  ['altar', 'Altar', 'altars?|shrine', { big: 1.4, wall: 1 }],
  ['statue', 'Statue', 'statues?|idols?|effig(?:y|ies)', { big: 1.2 }],
  ['throne', 'Throne', 'thrones?', { big: 1.3, wall: 1 }],
  ['table', 'Table', 'tables?|desks?|workbench', { big: 1.3 }],
  ['bar', 'Bar', 'bar counter|counter|the bar', { big: 1.7, wall: 1 }],
  ['chair', 'Chairs', 'chairs?|stools?|armchairs?', {}],
  ['bench', 'Bench', 'bench(?:es)?|pews?', {}],
  ['rug', 'Rug', 'rugs?|carpets?', { big: 1.5 }],
  ['cabinet', 'Cabinet', 'cabinets?|wardrobes?|cupboards?|dressers?|armoires?', { wall: 1 }],
  ['piano', 'Piano', 'pianos?|harpsichords?|organ', { wall: 1, big: 1.3 }],
  ['door', 'Door', 'doors?|doorways?|gates?|portcullis', { wall: 1 }],
  ['bed', 'Bed', 'beds?|cots?|bunks?|bedrolls?', { wall: 1 }],
  ['shelf', 'Shelves', 'book ?shel(?:f|ves)|bookcases?|shelves', { wall: 1, big: 1.3 }],
  ['chest', 'Chest', 'chests?|strongbox|coffers?|footlockers?', { wall: 1 }],
  ['barrel', 'Barrels', 'barrels?|casks?|kegs?', { wall: 1 }],
  ['crate', 'Crates', 'crates?|boxes', { wall: 1 }],
  ['pillar', 'Pillar', 'pillars?|columns?', {}],
  ['well', 'Well', 'wells', {}],
  ['well', 'Well', '(?:a|an|the|old|stone|dry) well', {}],
  ['fountain', 'Fountain', 'fountains?', { big: 1.5 }],
  ['pool', 'Pool', 'pools?|ponds?|puddles?|basin', { big: 1.7 }],
  ['river', 'River', 'rivers?|streams?|creek|brook|canal', { big: 1 }],
  ['bridge', 'Bridge', 'bridges?', { big: 1.9 }],
  ['waterfall', 'Waterfall', 'waterfalls?|cascades?(?= of water)', { wall: 1, big: 1.6 }],
  ['ledge', 'Ledge', 'ledges?|balcon(?:y|ies)|catwalks?', { wall: 1, big: 1.5 }],
  ['tree', 'Tree', 'trees?|oaks?', { big: 1.4 }],
  ['rock', 'Rocks', 'boulders?|rocks?', {}],
  ['stairs', 'Stairs', 'stairs?|staircase|stairway|steps lead', { wall: 1, big: 1.2 }],
  ['ladder', 'Ladder', 'ladders?', { wall: 1 }],
  ['pit', 'Pit', 'pits?|chasm|hole in the', { big: 1.5 }],
  ['web', 'Webs', 'webs?|cobwebs?', { wall: 1, big: 1.4 }],
  ['bones', 'Bones', 'bones?|skeletal remains|skulls?|corpses?|bodies', {}],
  ['cage', 'Cage', 'cages?', { big: 1.2 }],
  ['coffin', 'Coffin', 'coffins?|sarcophag(?:us|i)|caskets?', { big: 1.2 }],
  ['grave', 'Gravestone', 'gravestones?|tombstones?|headstones?', {}],
  ['cart', 'Cart', 'carts?|wagons?|carriages?', { big: 1.5 }],
  ['tent', 'Tent', 'tents?|pavilions?', { big: 1.6 }],
  ['boat', 'Boat', 'rowboats?|boats?|rafts?|canoes?', { big: 1.6 }],
  ['house', 'House', 'cottages?|huts?|houses?|cabins?|shacks?', { big: 2 }],
  ['tower', 'Tower', 'towers?|watchtowers?', { big: 1.9 }],
  ['cauldron', 'Cauldron', 'cauldrons?', { lit: 1 }],
  ['anvil', 'Anvil', 'anvils?', {}],
  ['crystal', 'Crystal', 'crystals?|gems?tones?', { lit: 1 }],
  ['fungus', 'Giant fungus', '(?:giant|huge|towering|tall|glowing|luminous) (?:mushrooms?|fungus|fungi|toadstools?)', { big: 1.5 }],
  ['mushrooms', 'Mushrooms', '(?<!(?:giant|huge|towering|tall|glowing|luminous) )(?:mushrooms?|fungus|fungi|toadstools?)', {}],
  ['rune', 'Circle of runes', 'runes?|magic circle|summoning circle|glyphs?|sigils?|pentagram', { lit: 1, big: 1.7 }],
  ['portal', 'Portal', 'portals?|rift', { lit: 1, big: 1.5 }],
  ['mirror', 'Mirror', 'mirrors?', { wall: 1 }],
  ['lever', 'Lever', 'levers?|winch', { wall: 1 }],
  ['banner', 'Banner', 'banners?|tapestr(?:y|ies)', { wall: 1 }],
  ['rubble', 'Rubble', 'rubble|debris|collapsed', {}],
  ['horse', 'Horse', 'horses?|mules?|ponies|pony', { big: 1.2 }],
].map(([draw, name, words, more]) => ({ draw, name, find: new RegExp(`\\b(?:${words})\\b`, 'gi'), ...more }));
/** What can be drawn, for the DM who adds something by hand: [[drawing, name]]. */
const FINDS = new Map();
for (const p of PROPS) FINDS.set(p.draw, [...(FINDS.get(p.draw) || []), p.find]);
/** The words that put a drawing into a place. */
export const wordsFor = (draw) => FINDS.get(draw) || [];
export const DRAWN = [...new Map(PROPS.map((p) => [p.draw, p.name]))];
const LIT = new Set(PROPS.filter((p) => p.lit).map((p) => p.draw));
const BIG = new Map(PROPS.map((p) => [p.draw, p.big || 1]));

const NUMBERS = { two: 2, three: 3, four: 4, five: 5, six: 6, several: 3, rows: 5, many: 5 };
// What is not there, or is no thing at all.
const HIDDEN = /\b(?:secret\w*|hid(?:e|es|ing|den)|conceal\w*|buried|invisible|behind|beneath|under(?:neath)?|really|actually|disguis\w*|ambush\w*|traps?|pits?|covers?|covered|alive|animat\w*|if|when|until|once|DC \d+)\b/i;
const SECRETIVE = new Set(['pit', 'lever', 'portal']);
const NOT_THERE = /\b(?:no|without|not a|isn't a|lacks?|missing|once (?:held|had))\s+(?:\w+\s+)?$/i;

// Words that many a place has. "This room is cold" says nothing of a crypt's floor, so its name goes before them.
const WEAK = new Set('room hall house keep chamber pass ridge mine den prison cell corridor vault wood tree road trail camp field farm inn shop ledge ice sea lair village city town fort snow icy'.split(' '));
const times = (text, words) => (words.length ? str(text).match(new RegExp(`\\b(?:${words.join('|')})(?:e?s)?\\b`, 'gi')) || [] : []).length;
/**
 * The ground a text speaks of. Its name says more than its words, and the first words more than the last.
 * `only`: 'strong' leaves out the words that many a place has.
 */
export function groundOf(name, text, otherwise = 'grass', only = null) {
  const first = str(text).slice(0, 500);
  let best = [0, otherwise];
  for (const [id, g] of Object.entries(GROUNDS)) {
    const words = g.words.split(' ').filter((w) => only !== 'strong' || !WEAK.has(w));
    const n = times(name, words) * 4 + times(first, words) * 2 + Math.min(4, times(text, words));
    if (n > best[0]) best = [n, id];
  }
  return best[1];
}
const LAND_OF = { forest: 'forest', mountain: 'mountain', swamp: 'swamp', coast: 'coast', underdark: 'cave', urban: 'town', desert: 'desert', arctic: 'snow', grave: 'grave', planar: 'void' };
const TERRAIN_OF = { forest: 'forest', grass: 'plains', swamp: 'swamp', desert: 'desert', snow: 'arctic', mountain: 'mountain', coast: 'coast', town: 'urban', hall: 'urban', temple: 'urban', stone: 'mountain', grave: 'grave', crypt: 'grave', cave: 'underdark', lava: 'mountain', ship: 'coast', void: 'planar' };

const lightOf = (text, otherwise) => (/\b(?:midnight|moonlight|moonlit|starlight|at night|by night|night falls)\b/i.test(text) ? 'night'
  : /\b(?:dusk|sunset|twilight|evening)\b/i.test(text) ? 'dusk' : /\b(?:pitch[- ]black|unlit|darkness|lightless)\b/i.test(text) ? 'dark' : otherwise);
const skyOf = (text, otherwise = 'none') => (/\b(?:thunder|lightning|storm)\b/i.test(text) ? 'storm' : /\b(?:rain|raining|drizzle|downpour)\b/i.test(text) ? 'rain'
  : /\b(?:snowfall|snowing|blizzard|falling snow)\b/i.test(text) ? 'snow' : /\b(?:fog|mist|misty|foggy)\b/i.test(text) ? 'fog' : /\b(?:ash|embers|cinders)\b/i.test(text) ? 'ash' : otherwise);
const TODAY = { mist: 'fog', drizzle: 'rain', rain: 'rain', downpour: 'storm', snow: 'snow', sleet: 'snow' };

/* ------------------------------------------------------------------ */
/* the shapes                                                          */
/* ------------------------------------------------------------------ */

const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Heroes in a room of so many feet: each on a square of their own by the west wall, `at` changed in place. */
function standIn(room, at, i, many) {
  const down = Math.max(1, Math.min(many, Math.floor((room.h - 24) / 40)));
  const [c, r] = [Math.floor(i / down), i % down];
  const on = Math.min(down, many - c * down);
  at[0] = Math.round(Math.min(room.x + room.w / 2 - 24, room.x - room.w / 2 + 28 + c * 40));
  at[1] = Math.round(room.y + (r - (on - 1) / 2) * 40);
}

/** Spots for things in a room that do not stand on each other. */
function spotter(room, R, taken = []) {
  const edge = room.poly ? wallOf(room) : null;
  return (near = null, apart = 78, wall = false) => {
    let best = null;
    for (let i = 0; i < 46; i += 1) {
      const a = R() * Math.PI * 2;
      const r = wall ? 0.78 : Math.sqrt(R()) * 0.72;
      const at = near && !wall ? [near[0] + (R() - 0.5) * (150 + i * 9), near[1] + (R() - 0.5) * (130 + i * 7)]
        : [room.x + Math.cos(a) * r * room.w / 2, room.y + Math.sin(a) * r * room.h / 2];
      at[0] = held(at[0], room.x - room.w * 0.42, room.x + room.w * 0.42);
      at[1] = held(at[1], room.y - room.h * 0.4, room.y + room.h * 0.4);
      const gap = taken.length ? Math.min(...taken.map((t) => far(t, at) - (t[2] || 0))) : 999;
      // Where the wall goes in and out, the middle of its box is no help: a spot has to be inside.
      const good = gap - (near ? far(near, at) * 0.15 : 0) - (edge && !inside(at, edge) ? 2000 : 0);
      if (!best || good > best.good) best = { good, at, gap };
      if (good < -1000) continue;
      if (gap > apart && !wall) break;
      if (gap > apart * 0.9 && wall && i > 6) break;
    }
    const at = best.at.map(Math.round);
    taken.push(at);
    return at;
  };
}

/* ------------------------------------------------------------------ */
/* the map of a scene                                                  */
/* ------------------------------------------------------------------ */

/** Where in a room a thing stands, as a lay has it: [its name, across, down, how far from there], from the middle, in parts of the room. */
export const PLACES = {
  'north wall': ['against the north wall', 0, -0.41, 0.32, 0.02], 'south wall': ['against the south wall', 0, 0.41, 0.32, 0.02], 'east wall': ['against the east wall', 0.42, 0, 0.02, 0.3], 'west wall': ['against the west wall', -0.42, 0, 0.02, 0.3],
  'northwest corner': ['in the northwest corner', -0.33, -0.32, 0.09, 0.09], 'northeast corner': ['in the northeast corner', 0.33, -0.32, 0.09, 0.09],
  'southwest corner': ['in the southwest corner', -0.33, 0.32, 0.09, 0.09], 'southeast corner': ['in the southeast corner', 0.33, 0.32, 0.09, 0.09],
  middle: ['in the middle', 0, 0, 0.1, 0.1], 'by the door': ['by the door', 0, 0, 0.05, 0.05],
};
export const WALLS = ['north', 'east', 'south', 'west'];
export const FEET = [5, 400];
const feet = (n) => Number.isFinite(n) && n >= FEET[0] && n <= FEET[1];
/**
 * What the DM kept of the sizes and places of a scene (page.run.lay, core/lay.js). Nothing else of it is ever drawn:
 * { rooms: Map(number -> { w, h, shape }) in feet, joins: [{ a, b, wall }], things: { id: { place, near } } }.
 */
export function layOf(page) {
  const lay = bag(page?.run?.lay);
  return {
    rooms: new Map(Object.entries(bag(lay.rooms)).filter(([, r]) => isBag(r) && feet(r.w) && feet(r.h)).map(([n, r]) => [Number(n), { w: r.w, h: r.h, shape: r.shape === 'round' ? 'round' : 'square' }])),
    joins: list(lay.joins).filter((j) => isBag(j) && Number.isInteger(j.a) && Number.isInteger(j.b) && j.a !== j.b && WALLS.includes(j.wall)),
    things: Object.fromEntries(Object.entries(bag(lay.things)).filter(([, t]) => isBag(t) && Object.hasOwn(PLACES, t.place))),
  };
}

const part = (n) => Number.isFinite(n) && n >= 0 && n <= 1;
/** Where the rooms of a place lie, as the DM pressed them on the book's own map (modes/dm/scan-guide.js), in parts of its width and height. */
export function spotsOf(page) {
  const lay = bag(page?.run?.lay);
  const at = new Map(Object.entries(bag(lay.at)).filter(([, p]) => isSpot(p) && p.every(part)).map(([n, p]) => [Number(n), p]));
  const edge = new Map(Object.entries(bag(lay.edge)).filter(([, all]) => list(all).length > 2 && all.length <= 60 && all.every((p) => isSpot(p) && p.every(part))).map(([n, all]) => [Number(n), all]));
  return { at, edge, tall: Number(lay.scan?.tall) > 0.1 && Number(lay.scan.tall) < 10 ? Number(lay.scan.tall) : 1,
    feet: Number(lay.scan?.feet) >= 10 && Number(lay.scan.feet) <= 20000 ? Number(lay.scan.feet) : null };
}
const boxOf = (all) => { const [xs, ys] = [all.map((p) => p[0]), all.map((p) => p[1])]; return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
/** The rooms as they lie in the book: Map(n -> { x, y, w, h, poly }), with how large the whole is. Those without a place stand below. */
function asPressed(rows, { at, edge, tall, feet: span }, sized) {
  const here = rows.filter((r) => at.has(r.n)).map((r) => {
    const e = edge.get(r.n);
    const b = e && boxOf(e);
    const [x, y] = b ? [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] : at.get(r.n);
    return { n: r.n, x, y: y * tall, ...(b ? { w: Math.max(0.004, b[2] - b[0]), h: Math.max(0.004, (b[3] - b[1]) * tall), e, b } : {}) };
  });
  const gap = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const near = (a) => Math.max(0.01, Math.min(1, ...here.filter((b) => b !== a).map((b) => gap(a, b))));
  const middle = (all) => all.sort((a, b) => a - b)[Math.floor(all.length / 2)];
  const known = here.filter((r) => r.w && sized.get(r.n)).map((r) => (sized.get(r.n).w * FOOT) / r.w);
  // So large that two rooms beside each other are two rooms, and that those drawn from the book have their size.
  const exact = Boolean(span) || known.length > 0;      // then what was drawn after the book has its true feet too
  let k = span ? span * FOOT : known.length ? middle(known) : Math.max(430 / middle(here.map(near)), 210 / Math.min(...here.map(near)));
  if (!span) for (const a of here) for (const b of here) {
    if (a === b || (a.w && b.w)) continue;
    const [A, B] = [sized.get(a.n), sized.get(b.n)];
    if (A && B) k = Math.max(k, Math.min(((A.w + B.w) / 2 * FOOT + 24) / (Math.abs(a.x - b.x) || 0.001), ((A.h + B.h) / 2 * FOOT + 24) / (Math.abs(a.y - b.y) || 0.001)));
  }
  k = held(k, 700, 9000);
  const out = new Map();
  for (const r of here) {
    const d = near(r) * k;
    const s = sized.get(r.n);
    const size = s ? { w: s.w * FOOT, h: s.h * FOOT } : r.w ? { w: r.w * k, h: r.h * k, ...(exact ? { sized: true } : {}) } : { w: held(d * 0.78, 120, 440), h: held(d * 0.62, 100, 340) };
    out.set(r.n, { x: r.x * k, y: r.y * k, w: Math.round(size.w), h: Math.round(size.h), ...(size.sized ? { sized: true } : {}),
      ...(r.e ? { poly: r.e.map(([x, y]) => [(x - (r.b[0] + r.b[2]) / 2) / r.w, ((y - (r.b[1] + r.b[3]) / 2) * tall) / r.h].map((v) => Math.round(v * 1000) / 1000)) } : {}) });
  }
  const all = [...out.values()];
  const [left, top, right, foot] = [Math.min(...all.map((r) => r.x - r.w / 2)) - 130, Math.min(...all.map((r) => r.y - r.h / 2)) - 130, Math.max(...all.map((r) => r.x + r.w / 2)) + 130, Math.max(...all.map((r) => r.y + r.h / 2)) + 130];
  for (const r of all) { r.x = Math.round(r.x - left); r.y = Math.round(r.y - top); }
  let [w, h] = [Math.max(700, right - left), Math.max(500, foot - top)].map(Math.round);
  // Those without a place stand below, where the map has none.
  const rest = rows.filter((r) => !out.has(r.n));
  const across = Math.max(1, Math.floor((w - 100) / 340));
  rest.forEach((r, i) => { const s = sized.get(r.n); out.set(r.n, { x: 200 + (i % across) * 340, y: h + 130 + Math.floor(i / across) * 300, w: s ? s.w * FOOT : 270, h: s ? s.h * FOOT : 210 }); });
  if (rest.length) h += 300 * Math.ceil(rest.length / across) + 20;
  return { w, h, rooms: out };
}

const CELL = { w: 560, h: 440 };
const ONE = { w: 1600, h: 1000 };
const MOST = { props: 26, foes: 24, heroes: 8, things: 110, room: 6 };

/* ------------------------------------------------------------------ */
/* who is meant                                                        */
/* ------------------------------------------------------------------ */

const NO_NAME = new Set(('the a an of and or old young big little fat tall fair bold blind mad poor good grand great high black white red blue green grey gray brown captain lord lady sir dame king queen prince princess duke duchess baron baroness '
  + 'count countess brother sister father mother master mistress mister mr mrs ms miss dr doctor saint st priest priestess elder chief uncle aunt granny grandma grandpa sergeant general commander mayor sheriff guard innkeeper smith wizard witch').split(' '));
const exact = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const called = new Map();
/** What finds somebody in a text: the whole name, or a word that is theirs alone. "The Baron" is not every "the", nor Captain Voss every captain. */
export function calls(name) {
  const n = str(name).trim();
  if (!called.has(n)) {
    const own = n.split(/\s+/).map((w) => w.replace(/^[^\p{L}]+|[^\p{L}]+$/gu, '')).filter((w) => w.length > 2 && /^\p{Lu}/u.test(w) && !NO_NAME.has(w.toLowerCase()));
    const whole1 = exact(n).replace(/^[Tt]he\s/, '[Tt]he ');
    if (called.size > 500) called.clear();
    called.set(n, n ? new RegExp(`(?<![\\p{L}\\p{N}])(?:${[whole1, ...own.map(exact)].join('|')})(?![\\p{L}\\p{N}])`, 'u') : /(?!)/);
  }
  return called.get(n);
}

/**
 * Does a text that is read aloud put them before the players? Their whole name does, or the first word of it that
 * is no title, standing alone. "The Stonehill Inn" and "Castle Zarovich" are places, and nobody of that name is in sight.
 */
export function isThere(text, name) {
  const n = str(name).trim();
  if (!n) return false;
  const whole1 = exact(n).replace(/^[Tt]he\s/, '[Tt]he ');
  if (new RegExp(`(?<![\\p{L}\\p{N}])${whole1}(?![\\p{L}\\p{N}]|'s|\\s+\\p{Lu})`, 'u').test(text)) return true;
  const own = n.split(/\s+/).find((w) => !NO_NAME.has(w.toLowerCase()));
  // A capital at the head of a sentence makes no name of a place.
  const said = str(text).replace(/\b(?:Here|There|Now|And|But|Then|As|When|While|Before|Behind|Beside|Near|Only|Inside|Outside|With|At|In|On|Old|Young|Sir|Lady|Lord|Captain|Count|King|Queen)(?=\s+\p{Lu})/gu, (w) => w.toLowerCase());
  return Boolean(own) && /^\p{Lu}[\p{L}'-]{2,}$/u.test(own) && new RegExp(`(?<![\\p{L}\\p{N}]|\\p{Lu}[\\p{L}'-]*\\s+)${exact(own)}(?![\\p{L}\\p{N}]|'s|\\s+\\p{Lu})`, 'u').test(said);
}

// As checks.js parts sentences, for a text that still has its links.
export const ENDS = /(?<=[.!?]["\u201d']?)(?<!\b(?:ft|vs|Mr|Mrs|Dr|St|p|pp|etc)\.)\s+(?=["\u201c'([]?[\p{Lu}\d])|\n+/u;
const HEAD = /^\s*(?:area\s+)?[A-Z]?(\d{1,2})[.:)]\s+([A-Z][^.:|\n]{2,40})[.:]\s*(.*)$/;
const HEAD_RAW = /^\s*(?:area\s+)?[A-Z]?\d{1,2}[.:)]\s+(?:\[[^\]\n]*\]\([^()\n]*\)|[^.:|\n])*[.:]\s*/;
const plainText = (t) => str(t).split(/(\]\([a-z]+\/[^()[\] \n]+\))/).map((x, i) => (i % 2 ? x : x.replace(/[*_]{1,3}(?=\S)|(?<=\S)[*_]{1,3}/g, ''))).join('').replace(/\u2019/g, "'");

/** The sentences of a page, each with the number of the room it speaks of, or null: [{ raw, text, aloud, room, opening, part }].
 * `opening`: it is read before anything else is said, so it is what they see as they come in. */
export function piecesOf(page, rows = roomsOf(page)) {
  const own = rows.length > 0 && rows.own === true;
  const out = [];
  let begun = false;
  let part = null;
  const add = (raw, aloud, room) => { const text = bare(raw).trim(); if (text) out.push({ raw: raw.trim(), text, aloud, room, opening: aloud && !begun, part }); };
  if (own) for (const r of rows) for (const t of r.text.split(ENDS)) add(t, false, r.n);
  const last = (r) => r.name.split(/\s+/).at(-1).toLowerCase();
  const finds = own ? rows.map((r) => {
    const w = last(r);
    const alone = w.length > 3 && !['room', 'hall', 'chamber'].includes(w) && rows.filter((x) => last(x) === w).length === 1;
    return [r.n, new RegExp(`\\b(?:${[exact(r.name.replace(/^the\s+/i, '')), ...(alone ? [exact(w)] : [])].join('|')})(?:e?s)?\\b`, 'i')];
  }) : [];
  let section = null;
  for (const p of partsOf(page)) {
    if (p.as !== 'read' && bare(p.text).trim()) begun = true;
    part = p;
    if (page.place) section = Number.isInteger(p.room) ? p.room : null;
    for (const para of plainText(p.text).split(/\n{2,}/)) {
      let room = null;
      for (let line of para.split('\n')) {
        const m = rows.length && !page.place ? HEAD.exec(bare(line)) : null;
        const to = m && rows.find((r) => r.n === Number(m[1]) && (!own || r.name.toLowerCase().includes(m[2].toLowerCase()) || m[2].toLowerCase().includes(r.name.toLowerCase())));
        if (to) { section = to.n; line = line.replace(HEAD_RAW, ''); }
        for (const t of line.split(ENDS)) {
          if (own && section === null) room = finds.find(([, f]) => f.test(bare(t)))?.[0] ?? room;
          add(t, p.as === 'read', section ?? room);
        }
      }
    }
    // One box is what they see as they come in, and the next is of somewhere else.
    if (rows.length && p.as === 'read' && bare(p.text).trim()) begun = true;
  }
  return out;
}
/**
 * Which boxes wait, and for which room: Map(part -> the room's number, or 0 when nothing says it). A box
 * that is not in it is read as they come in.
 */
export function readLater(page) {
  const rows = roomsOf(page);
  // In a whole place each box is its room's, and the first room is where they come in.
  if (page.place) return new Map(partsOf(page).filter((p) => p.as === 'read' && Number.isInteger(p.room) && p.room !== rows[0].n).map((p) => [p, p.room]));
  const out = new Map();
  if (rows.length) for (const p of piecesOf(page, rows)) if (p.aloud && !p.opening && p.room !== rows[0].n && !out.has(p.part)) out.set(p.part, p.room || 0);
  return out;
}

const DOES = /^(?:find|turn|say|open|go|take|use|place|pull|push|press|speak|read|roll|choose|pick|kill|defeat|talk|ask|give|bring|return|search|follow|enter|climb|put|make|tell|get|look|insert|touch|solve|reach|collect|gather|travel|leave|wait|cast)\b/i;
/** The rooms of a scene: of the list somebody wrote, or those the page numbers itself. None: it is one place. */
export function roomsOf(page) {
  // A whole place, out of all its pages (core/place-map.js).
  if (page.place) return page.place.rows.map((r) => ({ ...r, to: [...r.to] }));
  const own = thingsOf(page, 'map').map((x) => roomsIn(x.text)).find((r) => r.length > 1);
  if (own) return Object.assign(own, { own: true });
  const found = [];
  let before = '';
  for (const p of partsOf(page)) {
    for (const line of bare(p.text).split('\n')) {
      const m = HEAD.exec(line);
      if (m && found.length < 16 && !found.some((r) => r.n === Number(m[1]))) {
        // What to do, one after another, and what comes of a roll are numbered too.
        if (!found.length && ((/:\s*$/.test(before) && !/\b(?:areas?|rooms?|locations?|places)\b/i.test(before)) || /\b(?:rolls?|d(?:4|6|8|10|12|20|100))\b|\btable\W*$/i.test(before))) return [];
        found.push({ n: Number(m[1]), name: cut(m[2], 60), text: cut(m[3], 240), to: [] });
      }
      if (line.trim()) before = line;
    }
  }
  if (found.length < 2 || found.filter((r) => DOES.test(r.name)).length * 2 > found.length) return [];
  // The page does not say what leads where, so each leads to the next.
  found.forEach((r, i) => { if (found[i + 1]) { r.to.push(found[i + 1].n); found[i + 1].to.push(r.n); } });
  return found;
}

/** A word that is no such thing where it stands: light streams, smoke goes up in columns, a blow lands on a chest. */
function noThing(draw, word, before, after, said) {
  const w = word.toLowerCase();
  return (/^streams?$/.test(w) && /^\s+(?:through|in|into|down|from|out|over|across)\b/.test(after) && !/\b(?:an?|the|two|three|several|small|little|shallow|narrow)\s+$/i.test(before))
    || (/^columns?$/.test(w) && /^\s+of\s+(?:\w+\s+)?(?:smoke|light|dust|fire|flames?|text|steam|water|air|ash)\b/i.test(after))
    || (/^chests?$/.test(w) && (/(?:\b(?:his|her|their|its|your|my)|'s)\s+(?:[\w-]+\s+)?$/i.test(before) || /^\s+of\s+(?:whoever|anyone|any|whom)/i.test(after) || /\b(?:strikes?|hits?|stabs?|wounds?|pierces?)\b[^,;]*$/i.test(before)))
    || (/^House/.test(word) && /^\s+\p{Lu}/u.test(after)) || (draw === 'pit' && w === 'hole in the' && /^\s+(?:wall|door|roof|ceiling|fence|gate)/i.test(after))
    || (draw === 'table' && /\brolls?\b/i.test(said)) || (draw === 'door' && /\bnext\s+$/i.test(before));
}

/** What a text puts into a place: [{ draw, name, n, text }]. */
export function propsIn(text) {
  const out = new Map();
  for (const said of sentences(bare(text))) {
    for (const p of PROPS) {
      for (const m of said.matchAll(p.find)) {
        const before = said.slice(0, m.index);
        if (NOT_THERE.test(before) || noThing(p.draw, m[0], before, said.slice(m.index + m[0].length), said)) continue;
        // "A 30 foot bridge" is one bridge.
        const word = ['river', 'bridge'].includes(p.draw) ? 'one' : /(\d{1,2}|two|three|four|five|six|several|rows|many)\s+(?!(?:foot|feet|ft)\b)(?:of\s+)?(?:[\w-]+\s+)?$/i.exec(before)?.[1]?.toLowerCase();
        const n = held(word ? NUMBERS[word] || Number(word) || 1 : /s$/i.test(m[0]) && !/ss$/i.test(m[0]) ? 2 : 1, 1, 6);
        const had = out.get(p.draw);
        if (!had) out.set(p.draw, { draw: p.draw, name: p.name, wall: p.wall, n, text: cut(said, 220) });
        else had.n = Math.max(had.n, n);
      }
    }
  }
  return [...out.values()];
}

/** What a sentence has somebody do by themselves. */
export function habitIn(text, otherwise = 'still') {
  const t = str(text);
  return /\b(?:asleep|sleep(?:s|ing)?|dozing|snoring|slumber\w*|dormant)\b/i.test(t) ? 'sleep' : /\bpatrol\w*|\bmake (?:their|its) rounds?\b|\bpac(?:es?|ing)\b/i.test(t) ? 'patrol'
    : /\b(?:stands? guard|guard(?:s|ing)|keeps? watch|watch(?:es|ing) (?:the|over))\b/i.test(t) ? 'guard' : /\bdanc(?:es?|ing)\b/i.test(t) ? 'dance'
      : /\b(?:circl(?:es?|ing)|hover\w*|fl(?:y|ies|ying))\b/i.test(t) ? 'circle' : /\b(?:float(?:s|ing)?|drift(?:s|ing)?)\b/i.test(t) ? 'drift'
        : /\b(?:work(?:s|ing)|cook(?:s|ing)|hammer(?:s|ing)|digg?(?:s|ing)|eat(?:s|ing)|drink(?:s|ing)|play(?:s|ing)|chant(?:s|ing))\b/i.test(t) ? 'work'
          : /\b(?:wander\w*|roam\w*|prowl\w*|mill(?:s|ing) about)\b/i.test(t) ? 'wander' : otherwise;
}
const names = (text, name) => calls(name).test(str(text));
/** The sentences of a text that name somebody. */
const about = (text, name) => sentences(text).filter((s) => names(s, name)).join(' ');

/* ------------------------------------------------------------------ */
/* the foes, where the text has them                                   */
/* ------------------------------------------------------------------ */

// Said of the foe, right after its name: a ghoul that feasts on the dead is there.
const AWAY = /^(?:[,\s]+[\w'-]+){0,3}?[,\s]+(?:fled|died|left (?:for|town|last|the)|departed|(?:is|are|was|were|has|have|had|lies?)(?:\s+\w+){0,2}\s+(?:fled|gone|left|dead|died|killed|slain|departed|elsewhere|away))\b/i;
const COMES = /\b(?:reinforcements?|arrives?|joins?|comes?|appears?|emerges?|enters?|rush(?:es)?|runs?|ris(?:e|es)|awakens?|leaps?|springs?|bursts?|attacks?)\b/i;

/**
 * Where a page has its foes: [{ id, n, of, room, text, late, apart }]. `late`: the sentence that
 * brings them, for those who are not there yet. `apart`: spoken of, and not counted into the
 * fight (foesOn() in adventure.js), so they come out by themselves and not with the others.
 */
function foesIn(page, read, pieces, monsters) {
  const out = [];
  const waits = new Set([...read.waves, ...pieces.filter((p) => read.ifs.some((f) => p.text.includes(f.when) && p.text.includes(f.text))).map((p) => p.text)]);
  const nameOf = (id) => monsters.get(id)?.name || id.replace(/^own-.*/, '').replace(/-/g, ' ');
  const foes = foesOf(page, read);
  const kinds = [...new Map(foes.map((x) => [x.id, x])).values()];
  const finds = (word) => (word ? new RegExp(`((?:[\\w-]+\\s+){1,2})(?:${forms(word)})\\b`, 'i') : /(?!)/);
  /** "Two more goblins arrive": said without a link, it still brings two. Of the one whose name it is, or else has the word in it. */
  const unlinked = (text) => {
    for (const words of [(n) => [n], (n) => n.split(' ').filter((w) => w.length > 3)]) for (const k of kinds) for (const w of words(nameOf(k.id))) { const m = finds(w).exec(text); if (m && countSaid(m[1])) return [k.id, m[1]]; }
    return [];
  };
  for (const f of kinds) {
    const all = [];
    const word = nameOf(f.id);
    for (const p of pieces) {
      const late = !p.aloud && waits.has(p.text) && COMES.test(p.text) ? longHash(p.text) : null;
      const links = [...p.raw.matchAll(foeLinks())].filter((m) => m[2] === f.id).map((m) => m[1]);
      if (!links.length && late) { const [id, before] = unlinked(p.text); if (id === f.id) links.push(before); }
      for (const before of links) {
        const n = countSaid(before);
        const counted = n > 0 || /\b(?:an?|one|another|single|lone)\s+(?:[\w-]+\s+)?$/i.test(before);
        all.push({ id: f.id, n: n || 1, counted, room: p.room, text: p.text, late: late && counted ? late : null, gone: AWAY.test(p.raw.split(`](monsters/${f.id})`)[1] || '') });
      }
    }
    const there = all.filter((g) => !g.late);
    const late = all.filter((g) => g.late);
    // In one room the largest number counts, as in the fight. In two rooms there are two groups.
    const rooms = new Map();
    for (const g of there) { const k = g.room; const had = rooms.get(k); rooms.set(k, had ? { ...had, n: Math.max(had.n, g.n), counted: had.counted || g.counted, text: `${had.text} ${g.text}`, gone: had.gone && g.gone } : g); }
    let groups = [...rooms.values()];
    if (groups.some((g) => g.counted)) groups = groups.filter((g) => g.counted);
    if (groups.some((g) => g.room !== null)) groups = groups.filter((g) => g.room !== null);
    if (!groups.length && !late.length) groups = [{ id: f.id, n: f.count || 1, room: pieces.find((p) => p.room !== null && word && new RegExp(`\\b(?:${forms(word)})\\b`, 'i').test(p.text))?.room ?? null, text: '' }];
    if (f.named) groups = groups.filter((g) => !g.gone).slice(0, 1).map((g) => ({ ...g, apart: true }));
    if (groups.length === 1 && !late.length && !f.named && groups[0].room === null) groups[0] = { ...groups[0], n: f.count };
    let own = [...groups, ...late.map((g) => ({ ...g, apart: true }))];
    // The DM's own number goes before the book's.
    const said = page.run?.counts?.[f.id];
    if (Number.isInteger(said) && said >= 0 && own.length) {
      let more = said - (read.foes.find((x) => x.id === f.id)?.count || 1);
      // More or fewer than the book's: of the largest group first, and of those who come later last.
      for (const g of said === 0 ? [] : own.slice().sort((a, b) => Boolean(a.late) - Boolean(b.late) || b.n - a.n)) {
        const n = Math.max(0, g.n + more);
        more -= n - g.n;
        own = own.map((x) => (x === g ? { ...g, n } : x));
      }
      own = said === 0 ? [] : own.filter((g) => g.n > 0);
    }
    // One whom the DM added to those of the book is one more.
    const more = foes.filter((x) => x.id === f.id).length - 1;
    if (more > 0 && own[0]) own[0] = { ...own[0], n: own[0].n + more };
    out.push(...own);
  }
  return out;
}

/** What a map is laid out by. A copy of a campaign has other ids, so the DM's first change keeps what it was (modes/dm/map-desk.js). */
export const seedOf = (page) => (typeof page.run?.living?.seed === 'string' ? page.run.living.seed : longHash(page.id));
/**
 * The map of a page. `foes`: what the bestiary calls them, Map(id -> { name, size }).
 * `people`: the campaign's. `heroes`: [{ id, name, cls }]. `next`: the scenes it leads
 * to, [{ id, name }]. `sounds`: what was recorded for it, [{ id, name }].
 */
export function sceneMap({ page, like = null, monsters = new Map(), people = [], heroes = [], next = [], sounds = [], region = null, sky = null }) {
  const read = sceneOf(page);
  const parts = partsOf(page);
  const text = parts.map((p) => bare(p.text)).join('\n\n');
  const aloud = read.aloud.map((p) => bare(p.text)).join('\n\n');
  const seed = `scene:${seedOf(page)}`;
  const R = dice(seed);
  const lay = layOf(page);
  const rows = roomsOf(page);
  const has = (n) => rows.some((r) => r.n === n);
  // What the words of a whole place say of its ways counts at once, and what the DM kept of them counts before it.
  const kept = lay.joins.filter((j) => has(j.a) && has(j.b));
  const same = (j, q) => (j.a === q.a && j.b === q.b) || (j.a === q.b && j.b === q.a);
  const joins = [...kept, ...list(page.place?.joins).filter((j) => j.wall && !kept.some((q) => same(j, q)))];
  const pressed = spotsOf(page);
  for (const { a, b } of joins) for (const [x, y] of [[a, b], [b, a]]) { const r = rows.find((q) => q.n === x); if (!r.to.includes(y)) r.to.push(y); }
  const pieces = piecesOf(page, rows);
  const most = { props: MOST.props + Math.max(0, rows.length - 1) * MOST.room, things: MOST.things + Math.max(0, rows.length - 1) * (page.place ? 2 * MOST.room : MOST.room), foes: MOST.foes + (page.place ? rows.length * 4 : 0) };
  // What is read aloud says where they are. The DM's text may speak of what lies beneath, and is asked only when that says nothing.
  const ground = groundOf('', aloud, null, 'strong') || groundOf(page.name, '', null) || groundOf('', aloud || text, null) || (rows.length ? 'stone' : LAND_OF[region?.terrain] || 'grass');
  const G = GROUNDS[ground];

  // Where it is.
  let [w, h] = [ONE.w, ONE.h];
  let rooms;
  let ways = [];
  const sized = (n) => { const r = lay.rooms.get(n); return r ? { w: r.w * FOOT, h: r.h * FOOT, shape: r.shape, square: r.shape === 'square', sized: true } : {}; };
  if (rows.length) {
    const laid = layOut(rows, joins);
    const left = Math.min(...laid.cells.map((c) => c.x));
    const top = Math.min(...laid.cells.map((c) => c.y));
    // A row and a column are as wide as the widest in them. Those whose size is known take their feet and the way between.
    const wide = (key, from, size, gap, usual) => Array.from({ length: Math.max(...laid.cells.map((c) => c[key])) - from + 1 }, (_, i) => Math.max(...laid.cells.filter((c) => c[key] - from === i).map((c) => { const r = lay.rooms.get(c.n); return r ? r[size] * FOOT + gap : usual; }), 0) || usual);
    const [cols, lines] = [wide('x', left, 'w', 170, CELL.w), wide('y', top, 'h', 150, CELL.h)];
    const before = (all, i) => all.slice(0, i).reduce((n, v) => n + v, 0);
    [w, h] = [before(cols, cols.length) + 240, before(lines, lines.length) + 240];
    const at = new Map(laid.cells.map((c) => [c.n, c]));
    rooms = rows.map((r, i) => ({ id: `room:${r.n}`, n: r.n, name: r.name, label: r.name, text: r.text, seed: whole(R() * 1e6), square: !['cave', 'lava'].includes(ground) && Boolean(G.inside),
      x: Math.round(before(cols, at.get(r.n).x - left) + cols[at.get(r.n).x - left] / 2 + 120 + (R() - 0.5) * 50), y: Math.round(before(lines, at.get(r.n).y - top) + lines[at.get(r.n).y - top] / 2 + 120 + (R() - 0.5) * 40),
      w: Math.round(360 + R() * 90), h: Math.round(270 + R() * 70), seen: i === 0, ...sized(r.n) }));
    if (pressed.at.size > 1) {
      const laidOn = asPressed(rows, pressed, lay.rooms);
      [w, h] = [laidOn.w, laidOn.h];
      for (const r of rooms) Object.assign(r, laidOn.rooms.get(r.n));
    }
    if (page.place) for (const r of rooms) r.page = rows.find((x) => x.n === r.n).page;
    const by = new Map(rooms.map((r) => [r.n, r]));
    ways = laid.ways.map(([a, b]) => ({ id: `way:${a}-${b}`, a: by.get(a).id, b: by.get(b).id, hidden: page.place ? list(page.place.joins).some((j) => j.hidden && same(j, { a, b })) : /\bsecret\b/i.test(`${by.get(a).text} ${by.get(b).text}`) && /\bsecret (?:door|passage|way)/i.test(`${by.get(a).text} ${by.get(b).text}`) }));
  } else {
    rooms = [{ id: 'room:1', n: 1, name: '', label: '', text: '', seed: whole(R() * 1e6), square: Boolean(G.inside) && ground !== 'cave', x: w / 2, y: h / 2, w: G.inside ? 1260 : 1180, h: G.inside ? 740 : 700, seen: true, ...sized(1) }];
    // A room of a place that the DM drew again has the same wall here, and in a fight.
    if (like?.poly) Object.assign(rooms[0], { poly: like.poly }, rooms[0].sized ? {} : { h: Math.round(held(rooms[0].w * like.h / like.w, 300, 1000)) });
    // A room of so many feet has its own room around it, and is not lost on a map for a large one.
    if (rooms[0].sized) { [w, h] = [Math.max(560, rooms[0].w + 320), Math.max(420, rooms[0].h + 260)]; Object.assign(rooms[0], { x: w / 2, y: h / 2 }); }
  }
  // Where everything goes by the room, and not by the whole map.
  const close = rows.length > 0 || rooms[0].sized === true;

  const things = [];
  const used = new Map();
  const put = (thing) => {
    if (things.length >= most.things) return;
    // Two of the same are told apart by their number, so a change of the DM's finds the right one again.
    const n = (used.get(thing.id) || 0) + 1;
    used.set(thing.id, n);
    things.push({ seen: true, does: 'still', big: 1, label: '', note: '', ...thing, id: n > 1 ? `${thing.id}#${n}` : thing.id });
  };
  const finder = new Map();
  const taken = new Map();
  const spots = (room) => { if (!finder.has(room.id)) { taken.set(room.id, []); finder.set(room.id, spotter(room, R, taken.get(room.id))); } return finder.get(room.id); };
  const roomOf = (n, otherwise = rooms[0]) => rooms.find((r) => r.n === n) || otherwise;
  /** The room somebody is in: where their link stands, or where a sentence names them, else `otherwise`. */
  const roomFor = (name, otherwise, link = null) => roomOf((pieces.find((p) => p.room !== null && link && p.raw.includes(`](${link})`)) || pieces.find((p) => p.room !== null && names(p.text, name)))?.room, otherwise);

  // The party comes in from the left, or stands in the first room.
  const door = rooms[0];
  const way = close ? [door.x - door.w * 0.28, door.y + door.h * 0.2] : [w * 0.2, h * 0.66];
  const many = Math.min(heroes.length, MOST.heroes);
  const across = !close ? 2 : many > 6 ? 4 : many > 4 ? 3 : 2;
  const step = close ? Math.min(72, (door.h - 96) / Math.max(1, Math.ceil(many / across) - 1)) : 72;
  heroes.slice(0, MOST.heroes).forEach((c, i) => {
    const row = Math.floor(i / across) - (close ? (Math.ceil(many / across) - 1) / 2 : 1);
    const at = [Math.round(way[0] + (i % across) * 74), Math.round(close ? held(way[1] + row * step, door.y - door.h / 2 + 48 + Math.floor(i / across) * step, door.y + door.h / 2 - 48 - (Math.ceil(many / across) - 1 - Math.floor(i / across)) * step) : way[1] + row * 72)];
    if (door.sized) standIn(door, at, i, many);
    spots(door)(at, 1);
    taken.get(door.id).pop();
    taken.get(door.id).push(at);
    put({ id: `hero:${c.id}`, kind: 'hero', draw: 'hero', cls: c.cls, name: c.name, label: c.name, x: at[0], y: at[1], room: door.id });
  });

  // What stands there: in the room whose words speak of it, or in the one place.
  // Only what is read aloud is in sight by itself, and as many of it as that says. All else is the DM's
  // text, and may be a secret: it waits until the DM shows it. `secret`: not even with its room.
  const wants = [];
  for (const room of rooms) {
    const mine = pieces.filter((p) => (p.room ?? (rows.length ? null : 1)) === room.n);
    const loose = room === rooms[0] && rows.length ? pieces.filter((p) => p.room === null) : [];
    const words = (all) => all.map((p) => p.text).join('\n');
    const heard = [...mine.filter((p) => p.aloud), ...loose.filter((p) => p.opening)];
    const inSight = new Map(propsIn(words(heard)).map((p) => [p.draw, p.n]));
    const own = propsIn(words([...heard, ...mine.filter((p) => !p.aloud)]));
    // Said of the whole and of no room: the DM has it in the first, and it does not come into sight with that.
    const stray = propsIn(words(loose.filter((p) => !p.opening))).filter((p) => !own.some((o) => o.draw === p.draw)).map((p) => ({ ...p, stray: true }));
    for (const p of [...own, ...stray]) for (let i = 0; i < p.n; i += 1) wants.push({ p, i, room, seen: i < (inSight.get(p.draw) || 0) });
  }
  // One of each before the second of any, so that the last room is not the empty one.
  wants.sort((a, b) => Number(b.seen) - Number(a.seen) || a.i - b.i);
  const drawn = wants.slice(0, most.props);
  for (const { p, room, seen } of drawn) {
    const big = BIG.get(p.draw) || 1;
    // A river runs through all of it, and a bridge goes over the river.
    const wet = p.draw === 'bridge' && drawn.some((x) => x.p.draw === 'river' && x.room === room);
    const river = p.draw === 'river' ? [room.x + room.w * 0.12, room.y] : wet ? [room.x + room.w * 0.12, room.y + 20] : null;
    const [x, y] = river || spots(room)(null, 84 * big, Boolean(p.wall) && Boolean(G.inside));
    put({ id: `prop:${room.n}:${p.draw}`, kind: 'prop', draw: p.draw, name: p.name, label: p.name, x: Math.round(x), y: Math.round(y), big, room: room.id, note: p.text, lit: LIT.has(p.draw), seen, ...(p.stray || HIDDEN.test(p.text) || SECRETIVE.has(p.draw) ? { secret: true } : {}) });
  }

  const back = rooms.at(-1);
  const center = [Math.round(back.x + back.w * (close ? 0.1 : 0.16)), back.y];
  const met = (name) => about(text, name);
  for (const id of read.people) {
    const p = people.find((x) => x.id === id);
    // A book speaks of people who are somewhere else. Who came out of one stands where their card says.
    const at = list(p?.at);
    if (!p || (at.length && ![page.id, ...list(page.place?.rooms).map((r) => r.page)].some((x) => at.includes(x)))) continue;
    const room = roomFor(p.name, rooms[0], `people/${p.id}`);
    const [x, y] = spots(room)(close ? null : [w * 0.5, h * 0.45], 90);
    // Somebody the players have not met has no name yet.
    put({ id: `person:${p.id}`, kind: 'person', draw: 'person', name: p.name || 'Somebody', label: p.shown === false ? '' : p.name || '', x, y, room: room.id, seen: pieces.some((x) => x.aloud && (!rows.length || x.opening || x.room === room.n) && (x.raw.includes(`](people/${p.id})`) || isThere(x.text, p.name))), ...(HIDDEN.test(met(p.name)) ? { secret: true } : {}), does: habitIn(met(p.name), 'still'), note: cut((p.adventure && p.role) || p.notes?.at?.(-1) || p.role || '', 220) });
  }
  let count = 0;
  const numbers = new Map();
  const groups = foesIn(page, read, pieces, monsters);
  for (const f of groups) {
    const m = monsters.get(f.id);
    const word = m?.name || cut(f.id.replace(/^own-.*/, 'A foe').replace(/-/g, ' '), 60);
    const name = word.charAt(0).toUpperCase() + word.slice(1);
    const all = groups.filter((g) => g.id === f.id).reduce((n, g) => n + g.n, 0);
    const room = roomOf(f.room, back);
    const big = { Tiny: 0.7, Small: 0.85, Large: 1.5, Huge: 2, Gargantuan: 2.5 }[str(m?.size).split(' ')[0]] || 1;
    const fit = Math.min(f.n, 12, Math.max(0, most.foes - count));
    for (let i = 0; i < fit; i += 1) {
      count += 1;
      const no = (numbers.get(f.id) || 0) + 1;
      numbers.set(f.id, no);
      const [x, y] = spots(room)(close ? [room.x, room.y] : center, 84 * big);
      // No foe is on the players' screens before the DM shows it, and none says what it is.
      put({ id: `foe:${f.id}${f.late ? `~${f.late}` : ''}`, kind: 'foe', draw: 'foe', name: `${all > 1 ? `${name} ${no}` : name}${i === fit - 1 && f.n > fit ? `, and ${f.n - fit} more` : ''}`, kin: name, x, y, big, room: room.id, seen: false, does: habitIn(f.text, i % 2 ? 'guard' : 'patrol'), note: cut(f.text, 220),
        ...(f.apart ? { apart: true } : {}), ...(f.late ? { late: f.late } : {}) });
    }
  }
  /** The room a sentence of the DM's stands in. */
  const roomSaid = (words, otherwise) => { const w = bare(words).trim().slice(0, 30); return roomOf(w.length > 8 ? pieces.find((p) => p.room !== null && p.text.includes(w))?.room : null, otherwise); };
  read.traps.forEach((t) => {
    const room = roomSaid(t.text, rooms[Math.min(1, rooms.length - 1)]);
    const [x, y] = spots(room)(close ? null : [w * 0.42, h * 0.55], 90);
    put({ id: `trap:${longHash(t.text)}`, kind: 'trap', draw: 'trap', name: 'Trap', x, y, room: room.id, seen: false, note: cut(t.text, 260) });
  });
  for (const t of thingsOf(page, 'item')) {
    const room = roomFor(t.name, back);
    const [x, y] = spots(room)(null, 80);
    put({ id: `item:${t.id}`, kind: 'item', draw: 'item', name: t.name, x, y, room: room.id, seen: false, note: cut(t.text, 220) });
  }
  next.slice(0, 4).forEach((p, i, all) => {
    const room = back;
    const at = close ? [room.x + room.w * 0.44, room.y - room.h * 0.3 + i * (room.sized ? Math.min(60, room.h * 0.2) : 60)] : [w - 110, Math.round(h * ((i + 1) / (all.length + 1)))];
    put({ id: `exit:${p.id}`, kind: 'exit', draw: 'exit', name: `To ${p.name || 'the next scene'}`, x: Math.round(at[0]), y: Math.round(at[1]), room: room.id, seen: false, page: p.id });
  });
  // For the DM alone, whatever is pressed: where a check is asked and where a sound comes from.
  read.checks.slice(0, 8).forEach((c) => {
    const room = roomSaid(str(c.text), rooms[0]);
    const [x, y] = spots(room)(null, 74);
    put({ id: `check:${longHash(str(c.text) + c.dc)}`, kind: 'check', draw: 'check', own: true, name: `DC ${c.dc}`, x, y, room: room.id, seen: false, note: cut(c.text, 220) });
  });
  sounds.slice(0, 6).forEach((s) => {
    const [x, y] = spots(back)(null, 74);
    put({ id: `sound:${s.id}`, kind: 'sound', draw: 'sound', own: true, name: s.name, x, y, room: back.id, seen: false, sound: s.id, loop: s.loop === true });
  });

  // What the DM kept of where things stand. By dice of its own, so that nothing else moves for it.
  const doorAt = (room) => { const v = ways.find((q) => q.a === room.id || q.b === room.id); const o = v && rooms.find((r) => r.id === (v.a === room.id ? v.b : v.a)); if (!o) return [-0.4, 0.1]; const [x, y] = doorOf(room, o); return [((x - room.x) / room.w) * 0.8, ((y - room.y) / room.h) * 0.8]; };
  for (const t of things) {
    const said = t.kind === 'hero' ? null : lay.things[t.id] || lay.things[t.id.replace(/#\d+$/, '')];
    const room = said && rooms.find((r) => r.id === t.room);
    if (!room) continue;
    const L = dice(`${seed}:lay:${t.id}`);
    const [, px, py, dx, dy] = PLACES[said.place];
    const [cx, cy] = said.place === 'by the door' ? doorAt(room) : [px, py];
    const others = things.filter((o) => o !== t && o.room === t.room);
    let best = null;
    for (let i = 0; i < 24; i += 1) {
      const at = [room.x + held(cx + (L() * 2 - 1) * dx, -0.42, 0.42) * room.w, room.y + held(cy + (L() * 2 - 1) * dy, -0.41, 0.41) * room.h].map(Math.round);
      const gap = Math.min(999, ...others.map((o) => far([o.x, o.y], at)));
      if (!best || gap > best.gap) best = { at, gap };
    }
    [t.x, t.y] = best.at;
  }

  // And what grows or lies about. Its kinds come from the ground alone, never from what is hidden.
  const decor = [];
  const open = !G.inside;
  // By dice of its own, and clear of what is in sight alone: a gap in the trees would say that something is there.
  const D = dice(`${seed}:decor`);
  const crowd = things.filter((t) => t.seen).map((t) => [t.x, t.y, 30 * (t.big || 1)]);
  for (let i = 0; i < (rows.length ? rooms.length * 4 : 64); i += 1) {
    const room = rows.length ? rooms[i % rooms.length] : rooms[0];
    const a = D() * Math.PI * 2;
    const r = open && !rows.length ? 0.86 + D() * 0.75 : 0.62 + D() * 0.16;
    const at = [room.x + Math.cos(a) * r * room.w / 2, room.y + Math.sin(a) * r * room.h / 2];
    const draw = among(D, G.grows);
    // Nothing grows in the river, which runs from the top of the map to its foot.
    if (things.some((t) => t.draw === 'river' && t.seen && Math.abs(t.x - at[0]) < 120)) continue;
    const s = Math.round((0.75 + D() * 0.6) * 100) / 100;
    if (at[0] < 20 || at[1] < 20 || at[0] > w - 20 || at[1] > h - 20 || crowd.some((t) => far(t, at) < 66 + t[2]) || decor.some((d) => far([d.x, d.y], at) < (draw === 'house' ? 130 : 46))) continue;
    decor.push({ draw, x: Math.round(at[0]), y: Math.round(at[1]), s: draw === 'house' ? s * 1.5 : s, room: room.id });
  }

  const dark = G.light;
  return { v: 1, kind: 'scene', ...(page.place ? { place: true } : {}), id: `scene:${page.id}`, page: page.id, name: page.name || 'No name', label: '', w, h, ground, light: lightOf(aloud, dark),
    sky: G.inside ? 'none' : skyOf(aloud, TODAY[sky?.precip] || 'none'), rooms, ways, decor, things, lands: [], roads: [], undrawn: wants.length - drawn.length };
}

/* ------------------------------------------------------------------ */
/* the map of the world                                                */
/* ------------------------------------------------------------------ */

const SPOT = [['port', /\b(?:port|harbou?r|docks?|bay|haven)\b/i], ['tower', /\b(?:tower|spire|keep|castle|fort(?:ress)?|citadel|hold)\b/i], ['cave', /\b(?:caves?|cavern|mine|den|lair|tunnels?|deep)\b/i],
  ['temple', /\b(?:temple|shrine|abbey|monastery|chapel|sanctum)\b/i], ['ruin', /\b(?:ruins?|crypt|tomb|barrow|lost|fallen)\b/i], ['camp', /\b(?:camp|outpost|crossing|inn|tavern)\b/i], ['wood', /\b(?:wood|forest|grove|glade)\b/i]];
export const spotOf = (name) => SPOT.find(([, r]) => r.test(name))?.[0] || 'town';

/** The sea around these lands, and never less of it than a screen shows well. */
function frameOf(lands, edge) {
  const [x0, x1] = [Math.min(...lands.map((l) => l.x - l.w * 0.6)) - edge, Math.max(...lands.map((l) => l.x + l.w * 0.6)) + edge];
  const [y0, y1] = [Math.min(...lands.map((l) => l.y - l.h * 0.6)) - edge - 70, Math.max(...lands.map((l) => l.y + l.h * 0.6)) + edge];
  const [x, y] = [(x0 + x1) / 2, (y0 + y1) / 2];
  const w = Math.max(x1 - x0, 1200, (y1 - y0) * 1.3);
  const h = Math.max(y1 - y0, w * 0.55);
  return [x - w / 2, y - h / 2, x + w / 2, y + h / 2].map(Math.round);
}

/**
 * The world: a land for each region, with its places. Before there are regions the
 * chapters of the adventure stand in, so no campaign is without one. `at`: where
 * the DM's own map has a region's pin, { id: [0..1, 0..1] }. `skies`: { id: precip }.
 */
export function worldMap({ campaign, pages = [], scenes = [], heroes = [], at = {}, miles = null, tall = null, skies = {}, salt = '', seed: kept = '' }) {
  // `salt` is the DM's alone. Without it the lands could be drawn again for each number of them, until the hidden ones are counted.
  const seed = `world:${kept || longHash(campaign.id)}:${salt}`;
  const R = dice(seed);
  const regions = regionsOf(campaign);
  const factions = new Map(list(campaign.factions).map((f) => [f.id, f]));
  // Where the party is stands on the map, however many there are. It takes the last place, so the others keep theirs.
  const few = (all, n, now) => (all.length > n && now && all.indexOf(now) >= n ? [...all.slice(0, n - 1), now] : all.slice(0, n));
  const current = regions.find((r) => r.id === campaign.currentRegionId) || regions[0];
  const tops = scenes.filter((p) => (p.depth ?? 1) <= 1);
  const chapter = chapterOf(scenes, sceneWith(scenes, campaign.screen?.scene)?.id) || tops[0];
  let undrawn = Math.max(0, regions.length ? regions.length - 32 : tops.length - 24);
  const upTo = (all, n) => { undrawn += Math.max(0, all.length - n); return all.slice(0, n); };
  const rows = regions.length ? few(regions, 32, current).map((r) => ({ id: `land:${r.id}`, region: r.id, name: r.name || 'No name', terrain: r.terrain || 'forest', note: cut(r.note, 220),
    // As redact_campaign has it: a region out of a book is a secret until the party is there.
    seen: r.shown !== false || r.id === campaign.currentRegionId, here: r === current, by: factions.get(r.heldBy),
    places: upTo(placesIn(r.id, pages), 12).map((p) => ({ id: p.id, name: p.name, seen: p.shown === true, page: p.id })) }))
    : few(tops, 24, chapter).map((top) => {
      const i = tops.indexOf(top);
      const from = scenes.indexOf(top);
      const to = tops[i + 1] ? scenes.indexOf(tops[i + 1]) : scenes.length;
      const ground = groundOf(top.name, partsOf(top).map((p) => bare(p.text)).join('\n'), 'forest');
      return { id: `land:${top.id}`, name: top.name || 'No name', terrain: TERRAIN_OF[ground], note: 'A chapter of the adventure. Write a region for it, and that stands here.', seen: false, here: top === chapter,
        places: upTo(scenes.slice(from + 1, to), 12).map((p) => ({ id: p.id, name: p.name, seen: false, page: p.id })) };
    });

  // Around a middle, like the seeds of a sunflower. Neither where a land is nor how large says how many there are.
  const lands = rows.map((r, i) => {
    const a = i * 2.399963 + R() * 0.3;
    const out = 340 * Math.sqrt(i + 0.5);
    const size = Math.round(400 * (0.86 + R() * 0.26));
    const own = isSpot(at[r.region || r.id]) ? at[r.region || r.id] : null;
    return { ...r, label: r.name, seed: whole(R() * 1e6), w: size, h: Math.round(size * (0.78 + R() * 0.2)),
      x: own ? (own[0] - 0.5) * 3600 : Math.cos(a) * out * 1.2, y: own ? (own[1] - 0.5) * 2300 : Math.sin(a) * out * 0.9 };
  });
  // Push them apart until none stands on another.
  for (let turn = 0; turn < 160; turn += 1) {
    for (const a of lands) for (const b of lands) {
      if (a === b) continue;
      const [dx, dy] = [b.x - a.x || 1, b.y - a.y || 1];
      const d = Math.hypot(dx, dy);
      const need = (a.w + b.w) * 0.5 + 34;
      if (d < need) { const p = (need - d) / 2 / d; a.x -= dx * p; a.y -= dy * p; b.x += dx * p; b.y += dy * p; }
    }
  }
  // The sea goes around all of them.
  const [x0, y0, x1, y1] = lands.length ? frameOf(lands, 90) : [0, 0, 1200, 780];
  const [w, h] = [x1 - x0, y1 - y0];
  for (const l of lands) { l.x -= x0; l.y -= y0; }
  const things = [];
  for (const l of lands) {
    [l.x, l.y] = [Math.round(l.x), Math.round(l.y)];
    // Not on its name, which goes across the middle, and not where the party stands.
    const long = Math.min(l.w * 0.42, l.name.length * 11 + 20);
    const spot = spotter(l, R, [...[-1, -0.5, 0, 0.5, 1].map((k) => [l.x + k * long, l.y, 46]), [l.x, l.y + l.h * 0.2, 50]]);
    l.sky = TODAY[skies[l.region]] || 'none';
    // Whose land it is may be a faction that nobody has met.
    if (l.by) { l.colour = str(l.by.colour); l.held = l.by.name; l.open = l.by.public === true; }
    delete l.by;
    l.places.forEach((p) => {
      const [x, y] = spot(null, 74);
      things.push({ id: `place:${p.id}`, kind: 'place', draw: spotOf(p.name || ''), name: p.name || 'No name', label: p.name || '', x, y, big: 1, room: l.id, seen: p.seen, does: 'still', note: '', page: p.page });
    });
    delete l.places;
  }
  const here = lands.find((l) => l.here) || lands[0];
  if (here) heroes.slice(0, 1).forEach(() => things.unshift({ id: 'party', kind: 'party', draw: 'party', name: 'The party', label: 'The party', x: here.x, y: Math.round(here.y + here.h * 0.2), big: 1, room: here.id, seen: true, does: 'still', note: '' }));
  // How far it is, where the DM has said how wide their map is. It is the DM's: playersSee() does not name it.
  const spot = new Map(lands.map((l) => [l.id, at[l.region || l.id]]));
  const way = (a, b) => { const [p, q] = [spot.get(a), spot.get(b)]; return miles > 0 && isSpot(p) && isSpot(q) ? { miles: Math.max(1, Math.round(Math.hypot(p[0] - q[0], (p[1] - q[1]) * (tall || 1)) * miles)) } : {}; };
  const roads = lands.slice(1).map((l, i) => { const a = nearest(l, lands.slice(0, i + 1)).id; return { id: `road:${i + 1}`, a, b: l.id, ...way(a, l.id) }; });
  return { v: 1, kind: 'world', id: 'world', name: campaign.name || 'The world', label: campaign.name || '', w, h, ground: 'sea', light: 'day', sky: 'none', rooms: [], ways: [], decor: [], things, lands, roads, undrawn };
}
const nearest = (l, all) => all.slice().sort((a, b) => far([a.x, a.y], [l.x, l.y]) - far([b.x, b.y], [l.x, l.y]))[0];

/* ------------------------------------------------------------------ */
/* what the DM changed                                                 */
/* ------------------------------------------------------------------ */

const isBag = (x) => Boolean(x) && typeof x === 'object' && !Array.isArray(x);
const bag = (x) => (isBag(x) ? x : {});
const MAY = { thing: ['x', 'y', 'label', 'name', 'seen', 'does', 'big', 'note'], room: ['label', 'seen', 'x', 'y'] };
const only = (x, keys) => Object.fromEntries(Object.entries(bag(x)).filter(([k, v]) => keys.includes(k) && v !== undefined));

/** The room or the land of a spot: the nearest, by how large it is. */
export const roomAt = (map, x, y) => [...map.rooms, ...map.lands].sort((a, b) => Math.hypot((a.x - x) / a.w, (a.y - y) / a.h) - Math.hypot((b.x - x) / b.w, (b.y - y) / b.h))[0]?.id;

/** The map with the DM's changes over it. What a change is for and is not there any more is left alone. */
export function patched(map, patch) {
  const p = bag(patch);
  const things = bag(p.things);
  const rooms = bag(p.rooms);
  const added = list(p.add).filter((t) => isBag(t) && typeof t.id === 'string' && Number.isFinite(t.x) && Number.isFinite(t.y));
  const out = { ...map, ...(p.squares === true ? { squares: true } : {}) };
  if (typeof p.label === 'string') out.label = cut(p.label, 80);
  if (Object.hasOwn(GROUNDS, p.ground) && map.kind === 'scene') out.ground = p.ground;
  if (Object.hasOwn(LIGHTS, p.light)) out.light = p.light;
  if (Object.hasOwn(SKIES, p.sky)) out.sky = p.sky;
  const room = (r) => ({ ...r, ...only(rooms[r.id], MAY.room) });
  out.rooms = map.rooms.map(room);
  out.lands = map.lands.map(room);
  // Who stands in a room or on a land that was moved goes along, unless they were moved too.
  const moved = new Map([...map.rooms, ...map.lands].map((r, i) => { const now = [...out.rooms, ...out.lands][i]; return [r.id, [now.x - r.x, now.y - r.y]]; }));
  const shift = (t) => { const [dx, dy] = moved.get(t.room) || [0, 0]; return dx || dy ? { ...t, x: t.x + dx, y: t.y + dy } : t; };
  out.decor = map.decor.map(shift);
  out.things = [...map.things.map(shift), ...added.map((t) => ({ seen: true, does: 'still', big: BIG.get(t.draw) || 1, label: '', note: '', lit: LIT.has(t.draw), kind: 'prop', name: 'Something', ...t, added: true }))]
    .filter((t) => things[t.id]?.gone !== true)
    .map((t) => {
      const now = { ...t, ...only(things[t.id], MAY.thing) };
      // Who was put elsewhere is in the room they stand in now, and is seen or not with that.
      return now.x !== t.x || now.y !== t.y || t.added ? { ...now, room: roomAt(out, now.x, now.y) || t.room } : now;
    });
  return out;
}

/** Each takes the changes as they are and gives them back changed. */
export const changeThing = (patch, id, change) => ({ ...bag(patch), things: { ...bag(bag(patch).things), [id]: { ...bag(bag(bag(patch).things)[id]), ...change } } });
export const changeRoom = (patch, id, change) => ({ ...bag(patch), rooms: { ...bag(bag(patch).rooms), [id]: { ...bag(bag(bag(patch).rooms)[id]), ...change } } });
export const changeWhole = (patch, change) => ({ ...bag(patch), ...change });
export const addThing = (patch, thing) => ({ ...bag(patch), add: [...list(bag(patch).add), thing] });
export const takeOff = (patch, id) => (list(bag(patch).add).some((t) => t?.id === id)
  ? { ...bag(patch), add: patch.add.filter((t) => t?.id !== id), things: Object.fromEntries(Object.entries(bag(patch.things)).filter(([k]) => k !== id)) }
  : changeThing(patch, id, { gone: true }));
/** How many were taken off, for the way back. */
export const takenOff = (patch) => Object.entries(bag(bag(patch).things)).filter(([, v]) => v?.gone === true).map(([id]) => id);
export const bringBack = (patch) => ({ ...bag(patch), things: Object.fromEntries(Object.entries(bag(bag(patch).things)).map(([id, v]) => { const { gone, ...rest } = bag(v); return [id, rest]; })) });

/** The same for the DM's own screen: all of it, with its own ids. `hidden` is what the players do not see. */
/** How large somebody is drawn: to scale in a room whose feet are known, and otherwise large enough to be seen. */
const sizedIds = (map) => new Set(map.rooms.filter((r) => r.sized).map((r) => r.id));
const drawnBig = (t, exact) => (t.big || 1) * (['hero', 'foe', 'person'].includes(t.kind) && exact.has(t.room) ? TRUE_PIECE : 1);
/** Squares of 5 feet, where the DM has them on and the room has its true size. */
const squaresOf = (map, r) => (map.squares === true && r.sized ? { grid: 5 } : {});
export const dmSees = (map, { look = null, say = null, fx = [] } = {}) => ({ ...map, title: map.label || map.name, box: [0, 0, map.w, map.h], look, say, fx,
  rooms: map.rooms.map((r) => ({ ...r, label: map.place && r.name ? `${r.n > 99 ? `${Math.floor(r.n / 100)}${String.fromCharCode(96 + (r.n % 100))}` : r.n}. ${r.label || r.name}` : r.label || r.name, hidden: !r.seen, ...squaresOf(map, r) })), lands: map.lands.map((l) => ({ ...l, label: l.label || l.name, hidden: !l.seen })),
  ways: map.ways.flatMap((w) => { const [a, b] = [w.a, w.b].map((id) => map.rooms.find((r) => r.id === id)); return a && b ? [{ id: w.id, x1: a.x, y1: a.y, x2: b.x, y2: b.y }] : []; }),
  things: map.things.map((t) => ({ ...t, big: drawnBig(t, sizedIds(map)), label: t.label || t.name, hidden: !t.seen || t.own === true || !([...map.rooms, ...map.lands].find((r) => r.id === t.room)?.seen), ...(t.kind === 'hero' ? { hero: t.id.slice(5) } : {}) })) });

/* ------------------------------------------------------------------ */
/* what the players are sent                                           */
/* ------------------------------------------------------------------ */

/** Is it this one, or one of these: 'all:foe:goblin' is every goblin that came together. */
export const isOf = (t, who) => (str(who).startsWith('all:') ? t.id.replace(/#\d+$/, '') === who.slice(4) : t.id === who);
const PIC = /^data:image\/(?:png|jpeg|webp);base64,[\w+/=]+$/;
const MOST_PIC = 30000;
const DOOR = 34;

/** Where a way leaves a room, towards another one. */
function doorOf(from, to) {
  const [dx, dy] = [to.x - from.x, to.y - from.y];
  const k = Math.min(Math.abs(from.w / 2 / (dx || 0.01)), Math.abs(from.h / 2 / (dy || 0.01)));
  return [Math.round(from.x + dx * k), Math.round(from.y + dy * k), Math.round(from.x + dx * k + (dx / (Math.hypot(dx, dy) || 1)) * DOOR), Math.round(from.y + dy * k + (dy / (Math.hypot(dx, dy) || 1)) * DOOR)];
}

/**
 * The picture for the players, out of a map as it stands (core/map-play.js). Nothing is copied
 * over: each field is named here. A thing is in it when the DM shows it AND the
 * room or the land it is in is seen. A way to a room that is not seen is a door and no
 * more. An id is a number made with `salt`, which is the DM's alone, so a name cannot be
 * guessed from it. Where something is counts from the first room: from the edge of the
 * whole it would say how much there is beside.
 */
export function playersSee(map, { look = null, say = null, fx = [], playing = false, salt = '', squares = false } = {}) {
  const key = (id) => `m${longHash(`${salt}|${map.page || map.id}|${id}`)}`;
  const rooms = new Map(map.rooms.filter((r) => r.seen === true).map((r) => [r.id, r]));
  const lands = new Map(map.lands.filter((l) => l.seen === true).map((l) => [l.id, l]));
  const world = map.kind === 'world';
  const there = (room) => (world ? lands.has(room) : rooms.has(room));
  const things = map.things.filter((t) => t.seen === true && t.own !== true && there(t.room));
  const shown = new Set(things.map((t) => t.id));
  const exact = sizedIds(map);
  const ways = [];
  for (const way of map.ways) {
    const [a, b] = [rooms.get(way.a), rooms.get(way.b)];
    if (a && b) ways.push({ id: key(way.id), x1: a.x, y1: a.y, x2: b.x, y2: b.y });
    else if ((a || b) && !way.hidden) {
      const other = map.rooms.find((r) => r.id === (a ? way.b : way.a));
      const [x1, y1, x2, y2] = doorOf(a || b, other);
      ways.push({ id: key(way.id), x1, y1, x2, y2, door: true });
    }
  }
  // How large the whole of it is says how much is left. So only what is seen is framed.
  const all = [...rooms.values()];
  // An arena lies on its squares, and how many there are is told with them: the corner of the first is 0, 0.
  const box = squares ? [0, 0, map.w, map.h] : world && lands.size ? frameOf([...lands.values()], 90) : world || map.rooms.length < 2 || !all.length ? [0, 0, map.w, map.h] : [
    Math.min(...all.map((r) => r.x - r.w / 2)) - 90, Math.min(...all.map((r) => r.y - r.h / 2)) - 90, Math.max(...all.map((r) => r.x + r.w / 2)) + 90, Math.max(...all.map((r) => r.y + r.h / 2)) + 90].map(Math.round);
  const first = squares ? null : world ? map.lands[0] : map.rooms.length > 1 ? map.rooms[0] : null;
  const X = (x) => whole(x - (first ? first.x : 0));
  const Y = (y) => whole(y - (first ? first.y : 0));
  // Where the look goes and something bursts says where somebody is. So both go by who is in sight,
  // and by the middle of what is seen when nobody is.
  const mid = (of) => (of.length ? [of.reduce((n, t) => n + t.x, 0) / of.length, of.reduce((n, t) => n + t.y, 0) / of.length] : null);
  const center = mid(world ? [...lands.values()] : all) || [map.w / 2, map.h / 2];
  const whereOf = (f) => {
    if (typeof f.of !== 'string') return null;
    if (there(f.of)) return [f.x, f.y];
    const kind = { party: ['hero', 'party'], foes: ['foe'], people: ['person'], traps: ['trap'] }[f.of];
    return mid(things.filter((t) => (kind ? kind.includes(t.kind) : isOf(t, f.of))));
  };
  const eyes = isBag(look) ? whereOf(look) : null;
  return {
    kind: map.kind, title: cut(map.label, 80), ground: map.ground, light: map.light, sky: map.sky, box: [X(box[0]), Y(box[1]), X(box[2]), Y(box[3])], playing: Boolean(playing),
    rooms: all.map((r) => ({ id: key(r.id), label: cut(r.label, 60), x: X(r.x), y: Y(r.y), w: r.w, h: r.h, seed: r.seed, square: Boolean(r.square), ...(r.shape ? { shape: r.shape === 'round' ? 'round' : 'square' } : {}), ...(list(r.poly).length > 2 ? { poly: r.poly.slice(0, 60).map(([x, y]) => [Number(x) || 0, Number(y) || 0]) } : {}), ...(squares ? {} : squaresOf(map, r)) })),
    ways: ways.map((w) => ({ ...w, x1: X(w.x1), y1: Y(w.y1), x2: X(w.x2), y2: Y(w.y2) })),
    lands: [...lands.values()].map((l) => ({ id: key(l.id), label: cut(l.label, 60), x: X(l.x), y: Y(l.y), w: l.w, h: l.h, seed: l.seed, terrain: cut(l.terrain, 20), sky: l.sky, here: Boolean(l.here),
      ...(l.open && /^#[0-9a-f]{6}$/i.test(l.colour) ? { colour: l.colour } : {}) })),
    roads: map.roads.filter((r) => lands.has(r.a) && lands.has(r.b)).map((r) => ({ id: key(r.id), a: key(r.a), b: key(r.b) })),
    decor: map.decor.filter((d) => there(d.room)).map((d) => ({ draw: d.draw, x: X(d.x), y: Y(d.y), s: d.s })),
    things: things.map((t) => ({ id: key(t.id), kind: t.kind, draw: t.draw, label: cut(t.label, 60), x: X(t.x), y: Y(t.y), big: drawnBig(t, exact), does: t.does, lit: Boolean(t.lit),
      ...(t.kind === 'hero' ? { hero: t.id.slice(5), cls: cut(t.cls, 20) } : {}), ...(t.fallen ? { fallen: true } : {}),
      ...(t.kind === 'person' && typeof t.pic === 'string' && t.pic.length < MOST_PIC && PIC.test(t.pic) ? { pic: t.pic } : {}) })),
    look: eyes && { x: X(eyes[0]), y: Y(eyes[1]), w: whole(look.w) },
    // Who speaks is named by what the players call them, and only when they see them.
    say: say && cut(say.text, 1200) ? { n: whole(say.n), text: cut(say.text, 1200), ...(say.who && shown.has(say.who) ? { who: key(say.who), name: cut(things.find((t) => t.id === say.who).label, 60) } : {}) } : null,
    fx: list(fx).slice(-6).map((f) => { const p = whereOf(f) || center; return { n: whole(f.n), kind: cut(f.kind, 12), x: X(p[0]), y: Y(p[1]) }; }),
  };
}
