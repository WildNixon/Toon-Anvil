/**
 * The stage on the DM's desk: four lanes, and who stands in each.
 *
 * The rules are core/arena.js, and the places are on the rows of the fight
 * (runner.js). This file is what moves people: a foe when it attacks whoever the
 * DM chose, a hero when the player's roll comes in with the foe they tapped, and
 * anybody when the DM taps them and then a lane. Only this page writes places.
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
let held = null;          // whom the DM tapped, to put them somewhere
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

/* ---------- moving ---------- */

function noted(words, before) {
  const moves = [...(fight.arenaDm?.moves || []), { id: `m${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`, words, before }].slice(-MOVES_KEPT);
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
  if (walked) noted(walkWords(c, to, walked, left, swung), before);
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

/** The DM tapped somebody and then a lane. */
function byHand(id, place) {
  const c = find(id);
  if (!c || !arena.isPlaced(c)) return;
  const before = arena.placesOf(fight.combatants);
  runner.placeRows(arena.stand(fight.combatants, id, place, gap()));
  noted(`You put ${c.name} in ${arena.PLACE_NAMES[place].toLowerCase()}.`, before);
  // On their own side it is where they start the next fight too.
  if (place.startsWith(sideOf(c) === 'enemy' ? 'their' : 'your')) remember({ homes: { ...pref.homes, [homeKey(c)]: place.endsWith('back') ? 'back' : 'front' } });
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

/** The switch, beside what the players are shown. */
export function stageSwitch(redraw) {
  const on = isOn();
  return el('button', { class: 'act ghost small', type: 'button', 'data-keep': 'stage:switch', 'aria-pressed': String(on),
    title: 'The app keeps where everybody stands, in four places, and moves them as they attack. Nothing is stopped by it yet.',
    onClick: () => { turn(!on); redraw(); } }, on ? 'Stage: on' : 'Stage: off');
}

function chip(c, up, redraw) {
  const speed = speedOf(c);
  const other = held && held !== c.id ? find(held) : null;
  const on = (c.on || []).map((id) => find(id)?.name).filter(Boolean);
  const down = Number(c.hp) <= 0;
  const feet = other && arena.isPlaced(other) ? `${arena.feet(other, c)} ft from ${other.name}` : '';
  const walk = speed === null ? '' : c.id === up?.id ? `${Math.max(0, speed - (c.walked || 0))} of ${speed} ft left` : `speed ${speed}`;
  const said = [c.name, sideOf(c) === 'enemy' ? 'foe' : c.kind === 'pc' ? 'hero' : 'ally', down ? 'down' : '', walk, on.length ? `close to ${on.join(' and ')}` : '', feet].filter(Boolean).join(', ');
  return el('li', {}, el('button', { type: 'button', class: `lane-one is-${sideOf(c)}${c.id === up?.id ? ' is-up' : ''}${down ? ' is-down' : ''}`, 'data-keep': `lane:${c.id}`, 'data-lane-of': c.id,
    'aria-pressed': String(held === c.id), 'aria-label': said, onClick: () => { held = held === c.id ? null : c.id; redraw(); } },
  el('span', { class: 'lane-mark', 'aria-hidden': 'true' }), el('strong', {}, c.name),
  el('small', {}, [feet || walk, on.length ? `on ${on.join(', ')}` : ''].filter(Boolean).join(' · '))));
}

/** The four lanes, over the order. Nothing when the stage is off. */
export function panel(given) {
  ctx = { ...ctx, ...given };
  if (!fight.combatants.length || !isOn()) return [];
  if (settle()) queueMicrotask(save);
  const { redraw } = ctx;
  if (held && !find(held)) held = null;
  const up = fight.started ? fight.combatants[fight.turn] : null;
  const who = held ? find(held) : null;
  const lanes = arena.PLACES.map((place) => {
    const here = fight.combatants.filter((c) => arena.isPlaced(c) && arena.placeOf(c, gap()) === place);
    const name = arena.PLACE_NAMES[place];
    return el('div', { class: `lane is-${place}`, role: 'group', 'aria-label': name },
      who ? el('button', { type: 'button', class: 'lane-head is-open', 'data-keep': `lane-to:${place}`, 'data-lane': place, onClick: () => { byHand(held, place); held = null; redraw(); } }, `${name}: put ${who.name} here`)
        : el('h5', { class: 'lane-head' }, name),
      el('ul', {}, here.map((c) => chip(c, up, redraw))));
  });
  const pick = el('select', { 'aria-label': 'Feet between the front lines', 'data-keep': 'stage:gap' },
    arena.GAPS.map((g) => el('option', { value: String(g), selected: g === gap() || null }, `${g} feet`)));
  pick.addEventListener('change', () => { setGap(Number(pick.value)); redraw(); });
  const moves = fight.arenaDm?.moves || [];
  const last = moves.at(-1);
  return [el('section', { class: 'lanes', 'aria-label': 'The stage' },
    el('div', { class: 'lanes-top' }, el('h4', {}, 'The stage'), el('label', { class: 'lanes-gap' }, 'Front lines', pick, 'apart'),
      el('button', { class: 'act ghost small', type: 'button', 'data-keep': 'stage:off', onClick: () => { turn(false); redraw(); } }, 'Turn off'),
      el('span', { class: 'muted fine' }, fight.started ? (who ? `Tap a place for ${who.name}, or tap them again.` : 'Tap somebody, then a place, to move them by hand.')
        : 'The players see nobody\u2019s place until you roll initiative.')),
    el('div', { class: 'lanes-row' }, lanes),
    last ? el('p', { class: 'lanes-last', role: 'status' }, el('span', {}, last.words),
      el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'stage:undo', onClick: () => { undo(); redraw(); } }, 'Undo')) : null)];
}
