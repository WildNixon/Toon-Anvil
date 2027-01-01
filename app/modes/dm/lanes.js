/**
 * The stage on the DM's desk: four lanes, and who stands in each. While it is on they are the list of the fight:
 * the rows are the ones that runner.js draws, with their hit points, their fields and their keys.
 *
 * The rules are core/arena.js, and the places are on the rows of the fight
 * (runner.js). This file is what moves people: a foe when it attacks whoever the
 * DM chose, a hero when the player's roll comes in with the foe they tapped, and
 * anybody when the DM says so in the small menu (row-menu.js). Only this page writes places.
 *
 * Nothing counts yet. An attack is never stopped for want of feet: the move is
 * made, and the desk says by how much it was more than they had.
 *
 * No phone has this file. What a phone gets of it is `at` and `on`, after
 * initiative: redact_encounter() in tools/table.py.
 */

import { el, getState } from '../../core/store.js';
import * as arena from '../../core/arena.js';
import { derive } from '../../core/derive.js';
import { readActions } from '../../core/fight.js';
import * as runner from './runner.js';

const fight = runner.state;
const KEY = 'toon-anvil:stage';
const MOVES_KEPT = 6;
// More than one read can hold (60 attacks and 200 casts: hearCasts() in runner.js), so none comes round again.
const HEARD_KEPT = 400;
const OLD_MS = 10 * 60 * 1000;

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

/** Is the stage on for this fight? Before one has a word on it, the DM's last choice holds. */
export const isOn = () => (fight.arena ? arena.isOn(fight) : pref.on === true);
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
  if (!fight.arena) { fight.arena = { on: true, gap: gap() }; changed = true; }
  if (!fight.arenaDm) fight.arenaDm = { moves: [], heard: [], since: Date.now() };
  if (fight.combatants.some((c) => !arena.isPlaced(c))) {
    const homes = Object.fromEntries(fight.combatants.filter((c) => !arena.isPlaced(c)).map((c) => [c.id, pref.homes[homeKey(c)] || guess(c)]));
    runner.placeRows(arena.layOut(fight.combatants, { gap: gap(), homes }));
    changed = true;
  }
  return changed;
}

/* ---------- the feet somebody has ---------- */

/** Their speed where the fight is, or null when the app cannot read it. */
export function speedOf(c) {
  const hero = heroOf(c);
  if (hero) { const walk = sheetOf(hero).speeds?.walk; return Number.isFinite(walk) ? walk : null; }
  const stat = ctx.statOf(c, ctx.monsters);
  return stat ? arena.speedIn(arena.speedsOf(stat.speed)) : null;
}
const leftOf = (c) => { const speed = speedOf(c); return speed === null ? null : Math.max(0, speed - (c.walked || 0)); };

/** ", 35 ft" between two of them, for a list of names. Nothing where the stage is off. */
export const feetTo = (a, b) => (isOn() && arena.isPlaced(a) && arena.isPlaced(b) ? `, ${arena.feet(a, b)} ft` : '');

/* ---------- moving ---------- */

/** Whose turn it is, as a word to keep with a move: Undo is for the turn it was made in. */
const turnNow = () => `${fight.round}|${fight.started ? fight.combatants[fight.turn]?.id : ''}`;

function noted(words, before, who) {
  const moves = [...(fight.arenaDm?.moves || []), { id: `m${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`, words, before, who, turn: turnNow() }].slice(-MOVES_KEPT);
  fight.arenaDm = { ...(fight.arenaDm || { heard: [], since: Date.now() }), moves };
}

/** "walks 25 feet to Borin", and what it was more than they had. */
function walkWords(c, to, walked, left, close) {
  const over = left !== null && walked > left ? ` That is ${walked - left} feet more than the ${left} ${c.kind === 'pc' ? 'they' : 'it'} had left: a Dash, or yours to say.` : '';
  return `${c.name} ${close ? 'walks' : 'steps up'} ${walked} feet ${close ? 'to' : 'towards'} ${to.name}.${over}`;
}

/**
 * `c` attacks `to` with something that reaches { reach, range, long }, and
 * `throws` when it may be thrown as well as swung. True when somebody moved.
 */
function attackMoves(c, to, { reach, range, long = 0, ranged = false }) {
  if (!c || !to || c.id === to.id || !arena.isPlaced(c) || !arena.isPlaced(to)) return false;
  const left = leftOf(c);
  const before = arena.placesOf(fight.combatants);
  // Swung when it can be: a dagger is thrown only at one they cannot walk up to.
  const swung = !ranged && reach && (!range || (c.on || []).includes(to.id) || arena.toWalk(c, to, reach) <= (left ?? Infinity));
  let rows = fight.combatants;
  let walked = 0;
  if (swung) {
    const res = arena.melee(rows, c.id, to.id, Infinity, reach);
    ({ rows, walked } = res);
  } else if (range) {
    const res = arena.shot(c, to, Infinity, range, long);
    walked = res.walked || 0;
    if (walked) rows = arena.walk(rows, c.id, to.id, walked);
  } else return false;
  if (rows === fight.combatants) return false;
  runner.placeRows(rows.map((r) => (r.id === c.id ? { ...r, walked: (c.walked || 0) + walked } : r)));
  if (walked) noted(walkWords(c, to, walked, left, swung), before, c.id);
  return true;
}

/** A foe of the DM's rolled an attack at whoever it aims at. */
export function foeSwung(c, target, act) {
  if (!isOn() || !fight.started || !target) return;
  const far = arena.reachOf(act?.text);
  if (attackMoves(c, target, { reach: far.reach || (far.range ? 0 : 5), range: far.range, long: far.long, ranged: !far.reach && Boolean(far.range) })) save();
}

/** What a hero's roll reaches: the weapon on their sheet, or the spell in the book. */
function heroReach(c, ev) {
  const p = ev.payload;
  if (ev.type === 'attack') {
    const atk = (sheetOf(heroOf(c))?.attacks || []).find((a) => a.name === p.weapon);
    return atk ? arena.weaponReach(atk) : null;
  }
  const spell = (getState().compendium?.spells || []).find((s) => s.name === p.spell);
  const ft = spell ? arena.spellFeet(spell.range) : null;
  return ft === null || ft === Infinity ? null : ft <= 5 ? { reach: 5 } : { range: ft, ranged: true };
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
    if (!ev || typeof ev.id !== 'string' || ev.fightId !== fight.fightId || !['attack', 'spell_cast'].includes(ev.type) || typeof ev.payload?.aim !== 'string') return false;
    const at = Date.parse(ev.ts);
    if (done.has(ev.id) || !(at >= since)) return false;
    done.add(ev.id);
    return true;
  }).sort((a, b) => (a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : 0));
  if (!fresh.length) return false;
  let moved = false;
  for (const ev of fresh) {
    const c = fight.combatants.find((x) => x.kind === 'pc' && x.characterId === ev.characterId);
    const to = find(ev.payload.aim);
    // An aim counts at a row of this fight that stands against them, and nothing else does.
    const far = c && to && sideOf(c) !== sideOf(to) ? heroReach(c, ev) : null;
    if (far && attackMoves(c, to, far)) moved = true;
  }
  fight.arenaDm = { ...fight.arenaDm, heard: [...(fight.arenaDm.heard || []), ...fresh.map((ev) => ev.id)].slice(-HEARD_KEPT) };
  save();
  return moved;
}

/** The DM said where somebody stands. */
export function put(id, place) {
  const c = find(id);
  if (!c || !arena.isPlaced(c)) return;
  const before = arena.placesOf(fight.combatants);
  runner.placeRows(arena.stand(fight.combatants, id, place, gap()));
  noted(`You put ${c.name} in ${arena.PLACE_NAMES[place].toLowerCase()}.`, before, c.id);
  // On their own side it is where they start the next fight too.
  if (place.startsWith(sideOf(c) === 'enemy' ? 'their' : 'your')) remember({ homes: { ...pref.homes, [homeKey(c)]: place.endsWith('back') ? 'back' : 'front' } });
  save();
}

/** The four places for one of them, to be picked from: [{ id, name, here }]. Null off the stage. */
export function placesFor(id) {
  const c = find(id);
  if (!isOn() || !c || !arena.isPlaced(c)) return null;
  const now = arena.placeOf(c, gap());
  return arena.PLACES.map((place) => ({ id: place, name: arena.PLACE_NAMES[place], here: place === now }));
}

/** An older move, taken back for the one who made it and for nobody else. They are close again to whoever still stands beside them. */
function putBackOne(move) {
  const was = move.before?.[move.who];
  if (!was || !find(move.who)) return;
  const rows = arena.leave(fight.combatants, move.who).map((c) => (c.id === move.who ? { ...c, at: was.at } : c));
  const on = (was.on || []).filter((id) => rows.some((c) => c.id === id && Number(c.hp) > 0 && arena.isPlaced(c) && Math.abs(c.at - was.at) <= 5));
  runner.placeRows(rows.map((c) => (c.id === move.who ? { ...c, on } : on.includes(c.id) ? { ...c, on: [...(c.on || []), move.who] } : c)));
  fight.arenaDm = { ...fight.arenaDm, moves: fight.arenaDm.moves.filter((m) => m.id !== move.id) };
  save();
}

function undo() {
  const last = fight.arenaDm?.moves?.at(-1);
  if (!last) return;
  runner.placeRows(arena.putBack(fight.combatants, last.before));
  fight.arenaDm = { ...fight.arenaDm, moves: fight.arenaDm.moves.slice(0, -1) };
  save();
}

function turn(on) {
  remember({ on });
  fight.arena = { on, gap: gap() };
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
  fight.arena = { on: isOn(), gap: next };
  runner.placeRows(fight.combatants.map((c) => (moving.has(c.id) ? { ...c, at: c.at + by } : c)));
  // What stood under Undo was measured with the lines as they were, and so were the places Back would put back.
  if (fight.arenaDm) fight.arenaDm = { ...fight.arenaDm, moves: [] };
  runner.forgetPlaces();
  save();
}

/** As initiative is rolled: the stage of this fight, with everybody's feet back. */
runner.stage.begun = () => {
  if (!isOn()) return;
  fight.arena = { on: true, gap: gap() };
  fight.arenaDm = { moves: [], heard: [], since: Date.now() };
  settle();
  for (const c of fight.combatants) if (arena.isPlaced(c)) c.walked = 0;
};
runner.stage.heard = heard;

/* ---------- drawing ---------- */

/** The last move, for as long as the turn it was made in. */
function lastMove() {
  const last = fight.arenaDm?.moves?.at(-1);
  return last && last.turn === turnNow() ? last : null;
}

/** The switch, beside what the players are shown. */
export function stageSwitch(redraw) {
  const on = isOn();
  const press = el('button', { class: 'act ghost small', type: 'button', 'data-keep': 'stage:switch', 'aria-pressed': String(on),
    title: 'The app keeps where everybody stands, in four places, and moves them as they attack. Nothing is stopped by it yet.',
    onClick: () => { turn(!on); redraw(); } }, on ? 'Stage: on' : 'Stage: off');
  const pick = on ? el('select', { 'aria-label': 'Feet between the front lines', title: 'How many feet the two front lines stand apart', 'data-keep': 'stage:gap' },
    arena.GAPS.map((g) => el('option', { value: String(g), selected: g === gap() || null }, `${g} ft`))) : null;
  pick?.addEventListener('change', () => { setGap(Number(pick.value)); redraw(); });
  const last = on ? lastMove() : null;
  // Undo is here and not beside its words: these are in the list, and may be scrolled out of sight.
  return el('span', { class: 'stage-switch' }, last ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'stage:undo', 'data-press': `undo|${last.id}`,
    title: last.words, 'aria-label': `Undo: ${last.words}`, onClick: () => { undo(); redraw(); } }, 'Undo') : null, pick, press);
}

/** What a row says of where its fighter stands: the feet they have, and whom they trade blows with. */
function feetOf(c, up) {
  const speed = speedOf(c);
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

let seenMove = null;       // the last move that was drawn

/** The fight as four lanes: `rowOf` has the row of each by id. Null when the stage is off, and then the rows stand under each other. */
export function list(rowOf, given) {
  ctx = { ...ctx, ...given };
  if (!fight.combatants.length || !isOn()) return null;
  if (settle()) queueMicrotask(save);
  const { redraw } = ctx;
  const up = fight.started ? fight.combatants[fight.turn] : null;
  const move = fight.arenaDm?.moves?.at(-1)?.id;
  // Whoever walked is brought into sight, where the bar has taken some of the height.
  if (move && seenMove && move !== seenMove) requestAnimationFrame(() => document.querySelector('.lanes .combatant.is-picked')?.scrollIntoView({ block: 'nearest' }));
  seenMove = move || 'none';
  const top = [...moved(redraw), fight.started ? null : el('span', { class: 'muted fine' }, 'The players see nobody\u2019s place until you roll initiative.')].filter(Boolean);
  for (const c of fight.combatants) rowOf.get(c.id)?.querySelector('.c-ac')?.after(feetOf(c, up));
  return el('section', { class: 'order lanes', 'aria-label': 'The stage' },
    top.length ? el('div', { class: 'lanes-top' }, top) : null,
    el('div', { class: 'lanes-row' }, arena.PLACES.map((place) => {
      const here = fight.combatants.filter((c) => arena.isPlaced(c) && arena.placeOf(c, gap()) === place);
      return el('div', { class: `lane is-${place}${here.length ? '' : ' is-empty'}`, role: 'group', 'aria-label': arena.PLACE_NAMES[place] },
        el('h5', { class: 'lane-head' }, arena.PLACE_NAMES[place]), here.map((c) => rowOf.get(c.id)));
    })));
}
