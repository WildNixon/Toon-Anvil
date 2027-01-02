/**
 * The stage on the DM's desk: four lanes, and who stands in each. While it is on they are the list of the fight:
 * the rows are the ones that runner.js draws, with their hit points, their fields and their keys.
 *
 * The rules are core/arena.js, and the places are on the rows of the fight
 * (runner.js). This file is what moves people: a foe when it attacks whoever the
 * DM chose, a hero when the player's roll comes in with the foe they tapped, and
 * anybody when the DM says so in the small menu (row-menu.js). Only this page writes places.
 *
 * Distance counts: the long range, a foe on a shooter and Half Cover go into the
 * rolls of fightdesk.js from here (look, tilt), a blast has those who stand in it
 * (blast), and who was left or run past may strike (offers). Nothing is stopped for
 * want of feet: the move is made, and the desk says by how much it was more than
 * they had. What the DM chooses by hand goes before all of it.
 *
 * With a scene open the fight is laid on the squares of its living map (core/arena-map.js makes the board, core/grid.js
 * has its rules, grid-desk.js draws it). The functions here are the same for both: rules() says which of the two it is.
 *
 * No phone has this file. What a phone gets of it is `at` and `on`, after
 * initiative: redact_encounter() in tools/table.py.
 */

import { el, getState } from '../../core/store.js';
import * as arena from '../../core/arena.js';
import * as grid from '../../core/grid.js';
import { arenaOf, sizeFor } from '../../core/arena-map.js';
import { GROUNDS, playersSee, sceneMap } from '../../core/living-map.js';
import { fightMoved, mapForFight, overIt, regionNow } from './map-desk.js';
import { gridBox } from './grid-desk.js';
import { arenaPicture, asSeen } from '../../core/arena-view.js';
import { attacksAgainst, conditionRules } from '../../core/conditions.js';
import { derive } from '../../core/derive.js';
import { classOf } from '../../ui/classes.js';
import { readActions } from '../../core/fight.js';
import * as runner from './runner.js';

const fight = runner.state;
const KEY = 'toon-anvil:stage';
const MOVES_KEPT = 6;
// More than one read can hold (60 attacks and 200 casts: hearCasts() in runner.js), so none comes round again.
const HEARD_KEPT = 400;
const OLD_MS = 10 * 60 * 1000;
const SHOTS_KEPT = 40;

/** What this DM chose last: the switch, the gap, and who stands in back. On this browser only. */
const pref = { on: false, gap: arena.GAP, homes: {}, ...(() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } })() };
const remember = (more) => { Object.assign(pref, more); try { localStorage.setItem(KEY, JSON.stringify(pref)); } catch { /* it lasts the page */ } };

let ctx = { characters: [], sources: {}, monsters: [], statOf: () => null };
const find = (id) => fight.combatants.find((c) => c.id === id) || null;
const sideOf = (c) => (c.side === 'enemy' ? 'enemy' : 'ally');
const heroOf = (c) => (c.kind === 'pc' && (ctx.characters || []).find((x) => x.id === c.characterId)) || null;
const sheets = new Map();   // hero record -> its numbers, while the record is the same object
function sheetOf(hero) {
  if (!hero) return null;
  if (sheets.get(hero.id)?.of !== hero) sheets.set(hero.id, { of: hero, d: derive(hero, ctx.sources || {}) });
  return sheets.get(hero.id).d;
}

// The map on the big screen turns into the arena while the fight of that scene is on.
overIt((at) => (fight.started && isGrid() && fight.arenaDm?.of === at ? arenaPicture(asSeen(fight), { clsOf: (c) => classOf(heroOf(c)) || '' }) : null));

/** A fight in a scene is laid on its map, unless the DM turned that off. */
const wantsGrid = () => pref.grid !== false && Boolean(mapForFight());
/** Is the stage on for this fight, on the line or on squares? Before one has a word on it, the DM's last choice holds. */
export const isOn = () => (fight.arena ? arena.isOn(fight) : pref.on === true || ((beginning || !fight.started) && wantsGrid()));
let beginning = false;     // initiative is being rolled: a fight that is on already is not laid out anew by opening this page
/** The rules it goes by: those of the line, or of the squares when it has a board. */
const rules = () => grid.rulesOf(fight);
export const isGrid = () => rules().grid;
const isPlaced = (c) => rules().isPlaced(c);
/** What the line and its two numbers are, with the board when there is one. */
const arenaNow = (on, more = {}) => {
  const { board, map } = fight.arena || {};
  const next = { on, gap: gap(), ...(isRough() ? { rough: true } : {}), ...(board ? { board, ...(map ? { map } : {}) } : {}), ...more };
  return Object.fromEntries(Object.entries(next).filter(([k, v]) => v !== null && (k !== 'rough' || v)));
};
const gap = () => (fight.arena ? arena.gapOf(fight) : arena.GAPS.includes(pref.gap) ? pref.gap : arena.GAP);
const save = () => runner.publish({ quiet: true });

/* ---------- who stands where at the start ---------- */

/** What the DM is remembered by: a hero by who they are, a foe by its kind. */
const homeKey = (c) => (c.kind === 'pc' ? `pc:${c.characterId}` : `kind:${c.monsterId || c.name.replace(/\s+(?:#?\d{1,3}|[A-Z])$/, '')}`);

function guess(c) {
  const hero = heroOf(c);
  if (hero) {
    const d = sheetOf(hero);
    const arms = (d.attacks || []).filter((a) => a.kind === 'weapon' && a.name !== 'Unarmed Strike');
    const best = arms.slice().sort((a, b) => (b.attackBonus || 0) - (a.attackBonus || 0))[0];
    return arena.homeGuess({ melee: Boolean(best && !best.ranged), ranged: Boolean(best?.ranged), caster: Boolean(d.spellcasting?.saveDc),
      frail: (d.hitDice?.pools || []).every((p) => (p.die || 8) <= 6) });
  }
  const stat = ctx.statOf(c, ctx.monsters);
  if (!stat) return 'front';
  const acts = readActions(stat);
  const attacks = acts.filter((a) => a.kind === 'attack');
  return arena.homeGuess({ melee: attacks.some((a) => /_Melee/i.test(a.text)), ranged: attacks.some((a) => /_Ranged/i.test(a.text)),
    caster: acts.some((a) => /^spellcasting$/i.test(a.name)) });
}

/** Give a place to whoever has none. True when somebody got one. */
function settle() {
  if (!isOn()) return false;
  let changed = false;
  // Who is big hides others, and is hard to hide: the phones are told how big, and it is plain to see.
  for (const c of fight.combatants) {
    const size = c.kind === 'pc' ? null : arena.sizeRank(ctx.statOf(c, ctx.monsters)?.size);
    if (size !== null && size !== 2 && !c.size) { c.size = String(ctx.statOf(c, ctx.monsters).size).split(/[ ,]/)[0]; changed = true; }
  }
  const fresh = !fight.arena;
  if (fresh) { fight.arena = { on: true, gap: gap() }; changed = true; }
  if (!fight.arenaDm) fight.arenaDm = { moves: [], heard: [], since: Date.now() };
  if (fresh && wantsGrid()) layBoard();
  if (isGrid()) return seat() || changed;
  if (fight.combatants.some((c) => !arena.isPlaced(c))) {
    const homes = Object.fromEntries(fight.combatants.filter((c) => !arena.isPlaced(c)).map((c) => [c.id, pref.homes[homeKey(c)] || guess(c)]));
    runner.placeRows(arena.layOut(fight.combatants, { gap: gap(), homes }));
    changed = true;
  }
  return changed;
}

/* ---------- the board ---------- */

/** The map to lay it on: the scene of the DM's screen, or an open place. Its ground is the kind of place the DM said the fight is in, when they said one. */
function mapHere() {
  // By the names of FIGHT_PLACES in ui/art.js. With none chosen it is the land of the region.
  const ground = { hall: 'stone', underground: 'cave', town: 'town', forest: 'forest', swamp: 'swamp', desert: 'desert', mountain: 'mountain', coast: 'coast', arctic: 'snow', graveyard: 'grave', planes: 'void' }[fight.where];
  const look = (map) => (ground ? { ...map, ground, light: GROUNDS[ground].light } : map);
  const here = mapForFight();
  if (here) return { ...here, map: look(here.map) };
  const map = sceneMap({ page: { id: `fight-${fight.where || 'open'}`, name: '', parts: [] }, region: regionNow() });
  return { id: 'none', map: look(map), wind: null };
}
/** Who stands where on the map, for whoever has no square yet. True when somebody got one. */
function seat() {
  const { board: b } = fight.arena;
  const starts = fight.arenaDm.starts || { heroes: {}, foes: [], party: [3, b.h / 2], back: [b.w - 5, b.h / 2] };
  // Each of the foes the map has is the place of one of them.
  const left = (starts.foes || []).slice();
  const wants = {};
  for (const c of fight.combatants) {
    if (grid.isPlaced(c)) { const i = left.findIndex((f) => f.of === c.monsterId); if (i >= 0) left.splice(i, 1); continue; }
    if (c.kind === 'pc') { wants[c.id] = starts.heroes?.[c.characterId] || starts.party; continue; }
    const i = left.findIndex((f) => f.of === c.monsterId);
    const back = (pref.homes[homeKey(c)] || guess(c)) === 'back';
    wants[c.id] = i >= 0 && c.side === 'enemy' ? left.splice(i, 1)[0].sq : c.side === 'enemy' ? [starts.back[0] + (back ? 4 : 0), starts.back[1]] : starts.party;
  }
  const next = grid.settle(b, fight.combatants, wants);
  if (next === fight.combatants) return false;
  runner.placeRows(next);
  return true;
}
const saltNow = () => fight.arenaDm?.salt || Array.from(crypto.getRandomValues(new Uint32Array(3)), (n) => n.toString(36)).join('');
/** This is the board now, and the map under it. What the players get of the map is worked out with it. */
function setBoard(board, map = fight.arenaDm?.map, more = {}) {
  const salt = saltNow();
  fight.arenaDm = { moves: [], heard: [], since: Date.now(), ...(fight.arenaDm || {}), salt, map, ...more };
  fight.arena = arenaNow(true, { board, map: playersSee(map, { salt, squares: true }) });
}
/** The map of the scene, laid out on squares. `auto`: the DM chose nothing, so it may still grow with who comes in. */
function layBoard({ size = null, room = undefined } = {}) {
  const here = mapHere();
  let part = room === undefined ? (here.map.rooms.length > 1 ? (here.map.rooms.find((r) => here.map.things.some((t) => t.kind === 'hero' && t.room === r.id)) || here.map.rooms[0]).id : null) : room || null;
  const huge = fight.combatants.some((c) => grid.wideOf(c) >= 3);
  // A room of so many feet may hold fewer than there are. Then the whole place is laid out, unless the DM chose the room.
  const of = here.map.rooms.find((r) => r.id === part);
  if (room === undefined && of?.sized && (of.w * of.h) / grid.SQ ** 2 < 1.5 * fight.combatants.reduce((n, c) => n + grid.wideOf(c) ** 2, 0)) part = null;
  // The room the DM picks for the fight is one the players stand in.
  const map = { ...here.map, rooms: here.map.rooms.map((r) => (r.id === part ? { ...r, seen: true } : r)) };
  const got = arenaOf(map, { size: size || sizeFor(here.map, part, fight.combatants.length, huge), room: part, wind: here.wind });
  // Everybody is put down anew: the squares are others. What is undone from here on begins here.
  for (const c of fight.combatants) delete c.sq;
  setBoard(got.board, got.map, { secrets: got.secrets, starts: got.starts, painted: false, surprised: here.surprised || null, of: here.id, auto: size === null && room === undefined, parts: here.map.rooms.length > 1 ? here.map.rooms.map((r) => ({ id: r.id, name: r.name || `Room ${r.n}` })) : [], moves: [], offers: [], burns: [] });
  runner.forgetPlaces();
}
function turnGrid(on) {
  remember({ grid: on });
  if (on) { fight.arena = arenaNow(true); layBoard(); seat(); } else {
    fight.arena = arenaNow(pref.on === true, { board: null, map: null });
    fight.arenaDm = { moves: [], heard: fight.arenaDm?.heard || [], since: fight.arenaDm?.since || Date.now() };
    for (const c of fight.combatants) { delete c.sq; delete c.up; }
    runner.forgetPlaces();
    settle();
  }
  save();
}
/** Squares across and down, or another part of the place. */
function relay(more) { const { board, auto } = { ...fight.arena, ...fight.arenaDm }; layBoard({ size: auto && !more.size ? null : board.size, room: board.room || '', ...more }); fight.arenaDm = { ...fight.arenaDm, auto: false }; seat(); save(); }
/** The DM changed the ground, what fills the air, or what the players see of it. */
function changeBoard(board, map) { setBoard(board, map || fight.arenaDm.map, { painted: true }); runner.placeRows(grid.engage(board, fight.combatants)); save(); }

/** What somebody can do beside walking: the speeds they have, and whether it is rough all over. */
function goOf(c) {
  const hero = heroOf(c);
  const s = hero ? sheetOf(hero).speeds || {} : arena.speedsOf(ctx.statOf(c, ctx.monsters)?.speed);
  return { climb: s.climb > 0, swim: s.swim > 0, fly: c.up > 0, rough: isRough() };
}
/** The feet of Darkvision somebody has: of a foe from its block, of a hero from their own traits. */
function eyesOf(c) {
  const hero = heroOf(c);
  const said = hero ? (sheetOf(hero).features || []).map((f) => `${f.name} ${f.text}`).join('\n') : String(ctx.statOf(c, ctx.monsters)?.senses || '');
  return grid.eyesIn(said);
}

/* ---------- the feet somebody has ---------- */

/** Their speed where the fight is, or null when the app cannot read it. */
export function speedOf(c) {
  const hero = heroOf(c);
  if (hero) { const { walk, fly } = sheetOf(hero).speeds || {}; const now = c.up > 0 && fly > 0 ? fly : walk; return Number.isFinite(now) ? now : null; }
  const stat = ctx.statOf(c, ctx.monsters);
  if (stat && conditionRules(runner.nowOf(c).conditions).stop.length) return 0;
  return stat ? arena.speedIn(arena.speedsOf(stat.speed), c.up > 0 ? 'air' : 'land') : null;
}
const isRough = () => fight.arena?.rough === true;
/** Whose turn it is, as a word that no other turn has. */
const turnKey = () => `${fight.round}|${fight.combatants[fight.turn]?.id}`;
const dashed = (c) => fight.arenaDm?.dash?.id === c.id && fight.arenaDm.dash.turn === turnKey();
/** The feet of a turn of theirs: with a Dash, and on rough ground. Null when the app cannot read their speed. */
const feetOf = (c) => { const speed = speedOf(c); return speed === null ? null : arena.speedNow(speed, { rough: isRough() && !isGrid(), dash: dashed(c) ? 1 : 0 }); };
const leftOf = (c) => { const all = feetOf(c); return all === null ? null : Math.max(0, all - (c.walked || 0)); };

/* ---------- what the places mean for a roll ---------- */

const condsOf = (c) => runner.nowOf(c).conditions || [];
const canAct = (c) => Number(c.hp) > 0 && !conditionRules(condsOf(c)).idle.length;
/** One who can see and act spoils the aim of whoever it stands beside. */
const hinders = (c) => canAct(c) && !condsOf(c).includes('Blinded');
const textsOf = (c) => { const hero = heroOf(c); return hero ? (sheetOf(hero).features || []).map((f) => f.text) : (ctx.statOf(c, ctx.monsters)?.traits || []).map((t) => t.text); };

/** What an action of a foe reaches: its words, or the range of the spell it is (`far`). */
function farOf(act) {
  if (act && 'far' in act) return act.far;
  const far = arena.reachOf(act?.text);
  return { reach: far.reach || (far.range ? 0 : 5), range: far.range, long: far.long, ranged: !far.reach && Boolean(far.range) };
}
export const spellFar = arena.spellReach;

/** Did the DM say a cover for this one? It is in its Armor Class and its saves by then, and the stage adds nothing to it. */
export const coverSaid = (c) => Boolean(runner.ownOn(c, 'Cover'));

function aim(c, to, far, what) {
  if (!isOn() || !fight.started || !c || !to || !far) return null;
  const it = rules().aimAt(fight.combatants, c.id, to.id, far, leftOf(c) ?? Infinity, hinders, goOf(c));
  if (!it) return null;
  const spared = arena.sparedBy(textsOf(c), what);
  const cover = it.cover === 99 ? 99 : coverSaid(to) || (it.cover === 2 && spared.cover) || (it.cover === 5 && spared.most) ? 0 : it.cover;
  return { ...it, far: it.far && !spared.long, held: it.held && !spared.close, half: cover === 2, cover };
}
/** How an attack of this foe at that one stands, aimAt() of core/arena.js, or null when the stage is off. */
export const look = (c, to, act) => aim(c, to, farOf(act), act && 'far' in act ? null : act?.name || '');
/** What cover adds to an Armor Class. Behind total cover nobody can be aimed at, and if the DM lets them, it is the best there is. */
const adds = (at) => Math.min(5, at?.cover || 0);
/** The cover of the target of it, as what it adds to Armor Class. */
export const coverOf = (c, to, act) => adds(look(c, to, act));

const PACK = /Advantage on (?:an )?attack rolls? against a creature if at least one of [^.]*allies is within 5 feet/i;
/** What bends an attack of theirs from where the two stand: { up: [why], down: [why] }. */
export function tilt(c, to, act) {
  const at = look(c, to, act);
  if (!at) return { up: [], down: [] };
  const way = attacksAgainst(condsOf(to))[at.near ? 'near' : 'far'];
  const pack = textsOf(c).some((t) => PACK.test(t || '')) && fight.combatants.some((x) => x.id !== c.id && sideOf(x) === sideOf(c) && canAct(x) && (to.on || []).includes(x.id));
  const place = rules().tilt(at.rows, c, to, at, { weapon: !(act && 'far' in act), eyes: isGrid() ? eyesOf(c) : 0, theirs: isGrid() ? eyesOf(to) : null });
  return { up: [...place.up, way === 'advantage' && `${to.name} is ${condsOf(to).join(' and ')}`, pack && 'a friend beside the target'].filter(Boolean),
    down: [...place.down, at.far && 'long range', at.held && `a foe on ${c.name}`, way === 'disadvantage' && `${to.name} is ${condsOf(to).join(' and ')}`].filter(Boolean) };
}
/** One small word for the button of an attack, or ''. That it reaches whoever it stands beside is said by its row. */
export function tag(c, to, act) {
  const at = look(c, to, act);
  if (!at) return '';
  return [at.blocked ? 'no way to reach' : at.short ? `${at.short} ft short` : at.far ? 'long range' : at.walked ? `after ${at.walked} ft` : (c.on || []).includes(to.id) ? '' : 'reaches', at.held && 'a foe on it', at.cover === 99 ? 'total cover' : at.cover === 5 ? 'three-quarters cover' : at.cover && 'half cover'].filter(Boolean).join(', ');
}
/** Does it flank, by where they stand? Null when the stage cannot say. */
export const flanksNow = (c, to) => (isOn() && fight.started && to && isPlaced(c) && isPlaced(to) ? rules().flanks(fight.combatants, c, to) : null);
/** Are these two within 10 feet of each other? Null when the stage cannot say. */
export const besideNow = (a, b) => (isOn() && isPlaced(a) && isPlaced(b) ? rules().feet(a, b) <= 10 : null);

/* ---------- a blast ---------- */

let shown = null;            // the squares of the blast the DM asks a save for, until the desk is drawn again
export const clearBlast = () => { shown = null; };
const NO_COVER = /no benefit from (?:Half|cover)/i;
/**
 * Who stands in the area of a save: { area, spot, foes, friends, cover, ids }, or
 * null when the stage is off or nobody knows its area. `burst` is { by, text, range },
 * whoever makes it and the words it has. `at` is the row it is aimed at, and with
 * none it goes where it does best for them.
 */
export function blast({ by, text, range = null }, at = null) {
  const me = find(by);
  if (!isOn() || !fight.started || !me || !isPlaced(me)) return null;
  const area = arena.areaIn(text, Number.isFinite(range) ? range : null);
  if (!area) return null;
  const to = at && find(at);
  const on = to && isPlaced(to) ? rules().spotOf(to) : null;
  const got = on !== null ? { spot: on, ...rules().inBlast(fight.combatants, me, area, on) } : rules().bestSpot(fight.combatants, me, area);
  const from = area.range ? { spot: got?.spot } : me;
  if (isGrid()) shown = got ? grid.blastSquares(fight.arena.board, me, area, got.spot) : null;
  const ids = got ? [...got.foes, ...got.friends] : [];
  return { area, spot: got?.spot ?? null, foes: got?.foes || [], friends: got?.friends || [], ids, far: Boolean(to && area.range && rules().farOff(me, to) > area.range),
    coverFor: (id) => (!NO_COVER.test(text || '') && Boolean(got) && !coverSaid(find(id)) ? Math.min(5, rules().cover(fight.combatants, from, find(id))) : 0) };
}
/** Who of these has cover from one that makes a save of them, with no area to it: of `least` and more. */
export function covered(by, text, ids, least = 2) {
  const me = find(by);
  if (!isOn() || !fight.started || !me || NO_COVER.test(text || '')) return [];
  return ids.filter((id) => find(id) && sideOf(find(id)) !== sideOf(me) && !coverSaid(find(id)) && rules().cover(fight.combatants, me, find(id)) >= least);
}
/** What keeps a friend of this caster safe in a blast, by its name on their sheet. */
export const sparing = (by) => { const hero = find(by) && heroOf(find(by)); return hero ? (sheetOf(hero).features || []).map((f) => f.name).filter((n) => /^(Careful Spell|Sculpt Spells)$/i.test(n)) : []; };

/** ", 35 ft" between two of them, for a list of names. Nothing where the stage is off. */
export const feetTo = (a, b) => (isOn() && isPlaced(a) && isPlaced(b) ? `, ${rules().feet(a, b)} ft` : '');

/* ---------- moving ---------- */

function noted(words, before, who) {
  const moves = [...(fight.arenaDm?.moves || []), { id: `m${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`, words, before, who, turn: turnKey() }].slice(-MOVES_KEPT);
  fight.arenaDm = { ...(fight.arenaDm || { heard: [], since: Date.now() }), moves };
  return moves.at(-1).id;
}

/** "walks 25 feet to Borin", and what it was more than they had. */
function walkWords(c, to, at, left) {
  const close = at.way === 'melee';
  const it = c.kind === 'pc' ? 'they' : 'it';
  const fast = feetOf(c) === 0 ? conditionRules(condsOf(c)).stop : [];
  const over = fast.length ? ` But ${it === 'it' ? 'it is' : 'they are'} ${fast.join(' and ')}, with a speed of 0: yours to say.` : left !== null && at.walked > left ? ` That is ${at.walked - left} feet more than the ${left} ${it} had left: a Dash, or yours to say.` : '';
  return `${c.name} ${close ? 'walks' : 'steps up'} ${at.walked} feet ${close ? 'to' : 'towards'} ${to.name}.${over}`;
}

/** `c` attacks `to` as look() had it. True when somebody moved. */
function attackMoves(c, to, at) {
  if (!at) return false;
  const left = leftOf(c);
  // Nobody can walk closer and it still does not reach: a foe is on them, or it is too far.
  const stuck = at.blocked ? `${c.name} has no way to reach ${to.name} from there, and stays. Yours to say.`
    : at.short && !at.walked ? `${c.name} is ${at.short} feet short of ${to.name}, and stays where they are: a foe is on them. Yours to say.` : '';
  if (at.rows === fight.combatants) { if (stuck) { noted(stuck, grid.placesOf(fight.combatants), c.id); return true; } return false; }
  goes(c, at.rows, at.walked, walkWords(c, to, at, left));
  return true;
}

/** They walked so many feet: `next` is how everybody stands after it. Who may strike in passing, and what bit on the way, stands on the desk. */
function goes(c, next, walked, words) {
  const was = fight.combatants.map((x) => ({ ...x }));
  const before = grid.placesOf(fight.combatants);
  runner.placeRows(next.map((r) => (r.id === c.id ? { ...r, walked: (c.walked || 0) + walked } : r)));
  if (!walked) return;
  const way = isGrid() ? grid.wayTo(grid.reach(fight.arena.board, was, c.id, goOf(c)), c.sq) : [];
  const move = noted(`${words}${trapOn(c, way)}`, before, c.id);
  offer(c, was, move);
  if (way.length) bite(c, way, move);
}

/* ---------- what the ground does ---------- */

/** What is hidden and was stepped on, for the DM alone: " There is a hidden Trap where they went." */
function trapOn(c, way) {
  if (!(way.length && fight.arenaDm?.secrets?.length)) return '';
  const steps = way.flatMap((sq) => grid.spaceOf({ ...c, sq }));
  const on = fight.arenaDm.secrets.filter((t) => steps.some(([x, y]) => Math.max(Math.abs(x - t.sq[0]), Math.abs(y - t.sq[1])) < (t.r || 1)));
  return on.length ? ` Only you see this: they stepped on something hidden. ${on.map((t) => t.name).join(', ')}.` : '';
}
/** The ground they went over, or stand on at the start of their turn, has a say. The DM rolls it, or does not. */
function bite(c, way, move) {
  const more = grid.bitesOn(fight.arena.board, c, way).map((k) => ({ id: `${move}:${k.id}`, move, on: c.id, kind: k.id, turn: turnKey() }));
  if (more.length) fight.arenaDm = { ...fight.arenaDm, burns: [...(fight.arenaDm.burns || []).filter((b) => b.turn === turnKey()), ...more] };
}
const BITES = Object.fromEntries(Object.values(grid.KINDS).filter((k) => k.bites).map((k) => [k.id, k.bites]));
/** What the ground does to somebody and nobody has answered in this turn: [{ id, on, bites }]. */
export const burns = () => (!isGrid() || !fight.started ? [] : (fight.arenaDm?.burns || []).filter((b) => b.turn === turnKey() && BITES[b.kind])
  .map((b) => ({ ...b, on: find(b.on), bites: BITES[b.kind] })).filter((b) => b.on && Number(b.on.hp) > 0));
export function answerBurn(b) { fight.arenaDm = { ...fight.arenaDm, burns: (fight.arenaDm.burns || []).filter((x) => x.id !== b.id) }; save(); }
runner.stage.turned = (c) => { if (isGrid() && grid.isPlaced(c)) bite(c, [c.sq], `turn${fight.round}-${c.id}`); };

/** On their own feet to that square, by the DM's hand or the player's. What it was more than they had is said. */
export function walkTo(c, sq, asked = false) {
  const at = grid.walk(fight.arena.board, fight.combatants, c.id, sq, goOf(c));
  if (!at) { if (asked) noted(`${c.name} cannot get to where they wanted. Yours to say: drag them there if they can.`, grid.placesOf(fight.combatants), c.id); return Boolean(asked); }
  const left = leftOf(c);
  const over = left !== null && at.walked > left ? ` That is ${at.walked - left} feet more than the ${left} ${c.kind === 'pc' ? 'they' : 'it'} had left: a Dash, or yours to say.` : '';
  goes(c, at.rows, at.walked, `${c.name} walks ${at.walked} feet.${over}`);
  return true;
}

/* ---------- strikes in passing ---------- */

const reachOfRow = (c) => {
  const hero = heroOf(c);
  const all = hero ? (sheetOf(hero).attacks || []).filter((a) => !a.ranged).map((a) => arena.weaponReach(a).reach)
    : readActions(ctx.statOf(c, ctx.monsters)).filter((a) => a.kind === 'attack').map((a) => arena.reachOf(a.text).reach);
  return Math.max(0, ...all.filter(Number.isFinite));
};
const canStrike = (c) => !c.reacted && canAct(c) && (c.kind === 'pc' || reachOfRow(c) > 0);

/** `c` went on its own feet from where `was` has it: whoever it left or ran past is offered to the DM. Nobody strikes by themselves. */
function offer(c, was, move) {
  const texts = textsOf(c);
  if (texts.some((t) => /doesn['\u2019]t provoke (?:an )?Opportunity Attacks?/i.test(t || ''))) return;
  const acts = c.kind === 'pc' ? texts : (ctx.statOf(c, ctx.monsters)?.bonusActions || []).map((a) => a.text);
  const slips = acts.some((t) => /\bDisengage\b/.test(t || ''));
  const by = rules().strikesAt(was, fight.combatants, c.id, (x) => reachOfRow(x) || 5, goOf(c)).map(find).filter((x) => x && canStrike(x));
  if (!by.length) return;
  const left = new Set(was.find((x) => x.id === c.id)?.on || []);
  const more = by.map((x) => ({ id: `${move}:${x.id}`, move, by: x.id, on: c.id, left: left.has(x.id), slips, turn: turnKey() }));
  fight.arenaDm = { ...fight.arenaDm, offers: [...(fight.arenaDm.offers || []).filter((o) => o.turn === turnKey()), ...more] };
}
/** The strikes in passing nobody has answered in this turn: [{ id, by, on, left, slips }], with the rows. */
export const offers = () => (!isOn() || !fight.started ? [] : (fight.arenaDm?.offers || []).filter((o) => o.turn === turnKey())
  .map((o) => ({ ...o, by: find(o.by), on: find(o.on) })).filter((o) => o.by && o.on && Number(o.on.hp) > 0 && canStrike(o.by)));
/** Is that strike still to be rolled? Until the turn of whoever makes it comes: what they roll then is an attack of that turn. */
function stillGranted(g) {
  if (g.turn === turnKey()) return true;
  const place = (id) => fight.combatants.findIndex((c) => c.id === id);
  const [own, then] = [place(g.by), place(String(g.turn || '').split('|').slice(1).join('|'))];
  if (own < 0 || then < 0) return false;
  const until = own > then ? g.round : g.round + 1;
  return fight.round < until || (fight.round === until && fight.turn < own);
}
/** The DM answered one. With `strikes` the Reaction is spent, and the roll of a hero's player walks nobody. */
export function answerOffer(o, strikes) {
  const { offers: all = [], grants = [] } = fight.arenaDm;
  fight.arenaDm = { ...fight.arenaDm, offers: all.filter((x) => x.id !== o.id),
    ...(strikes && o.by.kind === 'pc' ? { grants: [...grants.filter((g) => g.by !== o.by.id), { by: o.by.id, on: o.on.id, round: fight.round, turn: turnKey() }] } : {}) };
  if (strikes) runner.setReacted(o.by.id, true);
  save();
}

/** A foe of the DM's rolled an attack at whoever it aims at. `at` is what look() said before the roll. */
export function foeSwung(c, target, at) {
  if (attackMoves(c, target, at)) save();
}

/** What a hero's roll reaches: the weapon on their sheet, or the spell in the book. */
function heroReach(c, ev) {
  const p = ev.payload;
  if (ev.type === 'attack') {
    const atk = (sheetOf(heroOf(c))?.attacks || []).find((a) => a.name === p.weapon);
    return atk ? arena.weaponReach(atk) : null;
  }
  return spellFar((getState().compendium?.spells || []).find((s) => s.name === p.spell));
}

/**
 * The players' rolls came in. One that says whom it was for moves its hero, hit
 * or miss, and once. True when somebody moved.
 */
function heard(events) {
  if (!isOn() || !fight.started || !fight.fightId || !fight.arenaDm) return false;
  const done = new Set(fight.arenaDm.heard || []);
  const now = Date.now();
  const since = Math.max(fight.arenaDm.since || 0, now - OLD_MS);
  // Once each: a line that comes twice in one read is no second walk. The clock of a phone may run ahead, so a
  // time that is still to come is taken as it is: what was heard is kept by its id, and more ids than a read holds.
  const fresh = (events || []).filter((ev) => {
    if (!ev || typeof ev.id !== 'string' || ev.fightId !== fight.fightId || (ev.type === 'stepped' ? !(isGrid() && Array.isArray(ev.payload?.to)) : !['attack', 'spell_cast'].includes(ev.type) || typeof ev.payload?.aim !== 'string')) return false;
    const at = Date.parse(ev.ts);
    if (done.has(ev.id) || !(at >= since)) return false;
    done.add(ev.id);
    return true;
  }).sort((a, b) => (a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : 0));
  if (!fresh.length) return false;
  let moved = false;
  const shots = [];
  let grants = (fight.arenaDm.grants || []).filter(stillGranted);
  for (const ev of fresh) {
    const c = fight.combatants.find((x) => x.kind === 'pc' && x.characterId === ev.characterId);
    if (ev.type === 'stepped') {
      // In their own turn they walk. Later it is for the DM to say, who is told.
      if (c && grid.isPlaced(c) && fight.combatants[fight.turn]?.id === c.id) { if (walkTo(c, ev.payload.to.map(Number), true)) moved = true; } else if (c) { noted(`${c.name} wanted to walk, and it is not their turn. Yours to say.`, grid.placesOf(fight.combatants), c.id); moved = true; }
      continue;
    }
    const to = find(ev.payload.aim);
    // An aim counts at a row of this fight that stands against them, and nothing else does.
    const far = c && to && sideOf(c) !== sideOf(to) ? heroReach(c, ev) : null;
    if (!far) continue;
    // The strike in passing the DM gave them: they stand where they stood.
    const grant = grants.find((g) => g.by === c.id && g.on === to.id);
    if (grant) { grants = grants.filter((g) => g !== grant); continue; }
    const at = aim(c, to, far, ev.type === 'attack' ? ev.payload.weapon || '' : null);
    shots.push({ id: ev.id, to: to.id, cover: adds(at) });
    if (attackMoves(c, to, at)) moved = true;
  }
  fight.arenaDm = { ...fight.arenaDm, grants, shots: [...(fight.arenaDm.shots || []), ...shots].slice(-SHOTS_KEPT), heard: [...(fight.arenaDm.heard || []), ...fresh.map((ev) => ev.id)].slice(-HEARD_KEPT) };
  save();
  return moved;
}

/** The cover that row had against a hit of a player's that waits, as it was when they rolled: 0, 2 or 5. */
export function coverWas(hitId, rowId) {
  const shot = isOn() && (fight.arenaDm?.shots || []).find((x) => hitId === x.id || hitId.startsWith(`${x.id}:`));
  return shot && shot.to === rowId && !coverSaid(find(rowId)) ? shot.cover : 0;
}

/** The DM said where somebody stands: one of the four places, or a square. */
export function put(id, place) {
  const c = find(id);
  if (!c || !isPlaced(c)) return;
  const before = grid.placesOf(fight.combatants);
  if (isGrid()) {
    const next = grid.stand(fight.arena.board, fight.combatants, id, place);
    if (next === fight.combatants || next.find((x) => x.id === id).sq.join() === before[id].sq.join()) return;
    runner.placeRows(next);
    noted(`You put ${c.name} on another square.`, before, c.id);
    save();
    return;
  }
  runner.placeRows(arena.stand(fight.combatants, id, place, gap()));
  noted(`You put ${c.name} in ${arena.PLACE_NAMES[place].toLowerCase()}.`, before, c.id);
  // On their own side it is where they start the next fight too.
  if (place.startsWith(sideOf(c) === 'enemy' ? 'their' : 'your')) remember({ homes: { ...pref.homes, [homeKey(c)]: place.endsWith('back') ? 'back' : 'front' } });
  save();
}

/** The four places for one of them, to be picked from: [{ id, name, here }]. Null off the stage. */
export function placesFor(id) {
  const c = find(id);
  if (!isOn() || isGrid() || !c || !arena.isPlaced(c)) return null;
  const now = arena.placeOf(c, gap());
  return arena.PLACES.map((place) => ({ id: place, name: arena.PLACE_NAMES[place], here: place === now }));
}

/** An older move, taken back for the one who made it and for nobody else. They are close again to whoever still stands beside them. */
function putBackOne(move) {
  const was = move.before?.[move.who];
  if (!was || !find(move.who)) return;
  const over = () => { fight.arenaDm = { ...fight.arenaDm, moves: fight.arenaDm.moves.filter((m) => m.id !== move.id), offers: (fight.arenaDm.offers || []).filter((o) => o.move !== move.id), ...(fight.arenaDm.burns ? { burns: fight.arenaDm.burns.filter((o) => o.move !== move.id) } : {}) }; save(); };
  if (isGrid()) { if (was.sq) runner.placeRows(grid.stand(fight.arena.board, fight.combatants, move.who, was.sq)); over(); return; }
  const rows = arena.leave(fight.combatants, move.who).map((c) => (c.id === move.who ? { ...c, at: was.at } : c));
  const on = (was.on || []).filter((id) => rows.some((c) => c.id === id && Number(c.hp) > 0 && arena.isPlaced(c) && Math.abs(c.at - was.at) <= 5));
  runner.placeRows(rows.map((c) => (c.id === move.who ? { ...c, on } : on.includes(c.id) ? { ...c, on: [...(c.on || []), move.who] } : c)));
  over();
}

function undo() {
  const last = fight.arenaDm?.moves?.at(-1);
  if (!last) return;
  runner.placeRows(grid.putBack(fight.combatants, last.before));
  fight.arenaDm = { ...fight.arenaDm, moves: fight.arenaDm.moves.slice(0, -1), offers: (fight.arenaDm.offers || []).filter((o) => o.move !== last.id), ...(fight.arenaDm.burns ? { burns: fight.arenaDm.burns.filter((o) => o.move !== last.id) } : {}) };
  save();
}

function turn(on) {
  remember({ on });
  fight.arena = arenaNow(on);
  if (on) settle();
  save();
}

function setGap(next) {
  const by = next - gap();
  if (!by || !arena.GAPS.includes(next)) return;
  // Their half of the line moves: whoever stands past the middle, and whoever trades blows with one of those.
  const middle = arena.LINE + gap() / 2;
  remember({ gap: next });
  const moving = new Set(fight.combatants.filter((c) => arena.isPlaced(c) && (c.at > middle || (c.at === middle && sideOf(c) === 'enemy'))).map((c) => c.id));
  for (let grew = true; grew;) {
    grew = false;
    for (const c of fight.combatants) {
      if (arena.isPlaced(c) && !moving.has(c.id) && (c.on || []).some((id) => moving.has(id))) { moving.add(c.id); grew = true; }
    }
  }
  fight.arena = arenaNow(isOn(), { gap: next });
  runner.placeRows(fight.combatants.map((c) => (moving.has(c.id) ? { ...c, at: c.at + by } : c)));
  // What stood under Undo was measured with the lines as they were, and so were the places Back would put back.
  if (fight.arenaDm) fight.arenaDm = { ...fight.arenaDm, moves: [] };
  runner.forgetPlaces();
  save();
}

/** Every foot costs two, for the whole fight. */
function setRough(on) { fight.arena = arenaNow(isOn(), { rough: on }); save(); }
/** Whoever is up dashes: their speed again, this turn. */
function setDash(id, on) { fight.arenaDm = { ...fight.arenaDm, dash: on ? { id, turn: turnKey() } : null }; save(); }

/** As initiative is rolled: the stage of this fight, with everybody's feet back. */
runner.stage.begun = () => { beginning = true; try { begin(); } finally { beginning = false; } };
function begin() {
  if (!isOn()) return;
  // The board the DM looked at before the roll is the one that is played on. What nobody chose grows with who came in.
  const { map, secrets, starts, salt, of, auto, parts, painted } = fight.arenaDm || {};
  const had = isGrid();
  fight.arena = had || fight.arena ? arenaNow(true) : null;
  fight.arenaDm = { moves: [], heard: [], since: Date.now(), ...(had ? { map, secrets, starts, salt, of, auto, parts, painted } : {}) };
  if (had && auto && !painted && sizeFor(mapHere().map, fight.arena.board.room, fight.combatants.length, fight.combatants.some((c) => grid.wideOf(c) >= 3)) !== fight.arena.board.size) layBoard();
  settle();
  for (const c of fight.combatants) if (isPlaced(c)) c.walked = 0;
}
runner.stage.heard = heard;
runner.stage.goesOut = fightMoved;
/**
 * The DM picked another kind of place. Before the fight begins, and while they chose nothing else of it, it is
 * laid out anew. After that only what the ground looks like is another: nobody is moved.
 */
runner.stage.elsewhere = () => {
  const { map, auto, painted } = fight.arenaDm || {};
  if (!isGrid() || !map) return;
  const { map: to } = mapHere();
  if (!fight.started && auto && !painted) { layBoard(); seat(); } else setBoard(fight.arena.board, { ...map, ground: to.ground, light: to.light, sky: to.sky });
};
runner.stage.cover = coverWas;

/* ---------- drawing ---------- */

/** The last move, for as long as the turn it was made in. */
function lastMove() {
  const last = fight.arenaDm?.moves?.at(-1);
  return last && last.turn === turnKey() ? last : null;
}

/** The switch, beside what the players are shown. */
export function stageSwitch(redraw) {
  const on = isOn();
  const last = on ? lastMove() : null;
  // This is drawn before the list, which is where a fight that is not begun gets its board.
  const gridOn = on && (isGrid() || (!fight.arena && wantsGrid()));
  const squares = el('button', { class: 'act ghost small', type: 'button', 'data-keep': 'stage:grid', 'aria-pressed': String(gridOn),
    title: 'The fight is laid on the map of the scene, on squares of 5 feet, with its heights, its cover and its ground. Nothing is stopped by it.',
    onClick: () => { turnGrid(!gridOn); redraw(); } }, gridOn ? 'Grid: on' : 'Grid');
  const press = el('button', { class: 'act ghost small', type: 'button', 'data-keep': 'stage:switch', 'aria-pressed': String(on),
    title: 'The app keeps where everybody stands, in four places, and moves them as they attack. Range, cover and blasts count from there. Nothing is stopped by it.',
    onClick: () => { turn(!on); redraw(); } }, on ? 'Stage: on' : 'Stage');
  const pick = on && !gridOn ? el('select', { 'aria-label': 'Feet between the front lines', title: 'How many feet the two front lines stand apart', 'data-keep': 'stage:gap' },
    arena.GAPS.map((g) => el('option', { value: String(g), selected: g === gap() || null }, `${g} ft`))) : null;
  pick?.addEventListener('change', () => { setGap(Number(pick.value)); redraw(); });
  const rough = on ? el('button', { class: `act ${isRough() ? '' : 'ghost '}small`, type: 'button', 'data-keep': 'stage:rough', 'aria-pressed': String(isRough()),
    'aria-label': 'Rough ground', title: 'Rough ground: every foot costs two, for the whole fight', onClick: () => { setRough(!isRough()); redraw(); } }, 'Rough') : null;
  // Undo is here and not beside its words: these are in the list, and may be scrolled out of sight.
  return el('span', { class: 'stage-switch' }, last ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'stage:undo', 'data-press': `undo|${last.id}`,
    title: last.words, 'aria-label': `Undo: ${last.words}`, onClick: () => { undo(); redraw(); } }, 'Undo') : null, rough, pick, gridOn ? null : press, squares);
}

/** What a row says of where its fighter stands: the feet they have, and whom they trade blows with. */
function feetSaid(c, up) {
  const speed = feetOf(c);
  const on = (c.on || []).map((id) => find(id)?.name).filter(Boolean);
  const mine = c.id === up?.id;
  const words = speed === null ? '' : mine ? `${Math.max(0, speed - (c.walked || 0))} of ${speed} ft left` : `${speed} ft`;
  return el('span', { class: 'c-feet', 'data-lane-of': c.id, title: speed === null || mine ? null : `Speed ${speed}` },
    words, on.length ? el('span', { class: 'c-on' }, `${words ? ' \u00b7 ' : ''}on ${on.join(', ')}`) : null);
}

/** The last move, for as long as the turn it was made in, and the older ones under a fold. */
function moved(redraw) {
  const all = fight.arenaDm?.moves || [];
  const last = lastMove();
  const old = all.filter((m) => m !== last && m.who && find(m.who)).reverse();
  return [last ? el('p', { class: 'lanes-last', role: 'status' }, last.words) : null,
  old.length ? el('details', { class: 'lanes-old', 'data-keep': 'stage:old', 'data-opened': 'false' }, el('summary', {}, 'Older moves'),
    el('ul', {}, old.map((m) => el('li', {}, el('span', {}, m.words), el('button', { type: 'button', class: 'act ghost small', 'data-press': `back|${m.id}`,
      'aria-label': `Put ${find(m.who).name} back to before: ${m.words}`, onClick: () => { putBackOne(m); redraw(); } }, 'Put back'))))) : null];
}

/** What the desk knows of them, for whoever asks before the list is drawn. */
export const know = (given) => { ctx = { ...ctx, ...given }; };

let seenMove = null;       // the last move that was drawn

/** The fight as four lanes: `rowOf` has the row of each by id. Null when the stage is off, and then the rows stand under each other. */
export function list(rowOf, given) {
  know(given);
  if (!fight.combatants.length || !isOn()) return null;
  if (settle()) queueMicrotask(save);
  const { redraw } = ctx;
  const up = fight.started ? fight.combatants[fight.turn] : null;
  const move = fight.arenaDm?.moves?.at(-1)?.id;
  // Whoever walked is brought into sight, where the bar has taken some of the height.
  if (move && seenMove && move !== seenMove) requestAnimationFrame(() => document.querySelector('.lanes .combatant.is-picked')?.scrollIntoView({ block: 'nearest' }));
  seenMove = move || 'none';
  const top = [...moved(redraw), fight.started ? null : el('span', { class: 'muted fine' }, 'The players see nobody\u2019s place until you roll initiative.')].filter(Boolean);
  for (const c of fight.combatants) rowOf.get(c.id)?.querySelector('.c-ac')?.after(feetSaid(c, up));
  if (up && isPlaced(up)) {
    rowOf.get(up.id)?.querySelector('.c-act')?.append(el('button', { class: `act ${dashed(up) ? '' : 'ghost '}small`, type: 'button', 'data-keep': 'stage:dash', 'aria-pressed': String(dashed(up)),
      'aria-label': `${up.name} dashes`, title: 'Their speed once more, this turn', onClick: () => { setDash(up.id, !dashed(up)); redraw(); } }, 'Dash'));
  }
  if (isGrid()) {
    return el('section', { class: 'arena-desk', 'aria-label': 'The arena' }, top.length ? el('div', { class: 'lanes-top' }, top) : null,
      gridBox({ fight, redraw, blast: shown, up, clsOf: (c) => classOf(heroOf(c)) || '', goOf, leftOf: (c) => leftOf(c) ?? 30,
        walk: (c, sq) => { if (walkTo(c, sq)) { save(); return true; } return false; }, put, relay, change: changeBoard,
        lift: (c, feet) => { const before = grid.placesOf(fight.combatants); c.up = Math.max(0, feet); noted(c.up ? `${c.name} is ${c.up} feet off the ground.` : `${c.name} is on the ground.`, before, c.id); runner.placeRows(grid.engage(fight.arena.board, fight.combatants)); save(); } }),
      el('div', { class: 'order' }, el('div', { class: 'order-head', 'aria-hidden': 'true' }, ['Turn', 'Name', 'Hit points', 'AC', 'Damage or healing'].map((t) => el('span', {}, t))), fight.combatants.map((c) => rowOf.get(c.id))));
  }
  return el('section', { class: 'order lanes', 'aria-label': 'The stage' },
    top.length ? el('div', { class: 'lanes-top' }, top) : null,
    el('div', { class: 'lanes-row' }, arena.PLACES.map((place) => {
      const here = fight.combatants.filter((c) => arena.isPlaced(c) && arena.placeOf(c, gap()) === place);
      return el('div', { class: `lane is-${place}${here.length ? '' : ' is-empty'}`, role: 'group', 'aria-label': arena.PLACE_NAMES[place] },
        el('h5', { class: 'lane-head' }, arena.PLACE_NAMES[place]), here.map((c) => rowOf.get(c.id)));
    })));
}
