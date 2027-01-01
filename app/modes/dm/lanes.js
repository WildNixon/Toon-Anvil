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
 * No phone has this file. What a phone gets of it is `at` and `on`, after
 * initiative: redact_encounter() in tools/table.py.
 */

import { el, getState } from '../../core/store.js';
import * as arena from '../../core/arena.js';
import { attacksAgainst, conditionRules } from '../../core/conditions.js';
import { derive } from '../../core/derive.js';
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
  // Who is big hides others, and is hard to hide: the phones are told how big, and it is plain to see.
  for (const c of fight.combatants) {
    const size = c.kind === 'pc' ? null : arena.sizeRank(ctx.statOf(c, ctx.monsters)?.size);
    if (size !== null && size !== 2 && !c.size) { c.size = String(ctx.statOf(c, ctx.monsters).size).split(/[ ,]/)[0]; changed = true; }
  }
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
  if (stat && conditionRules(runner.nowOf(c).conditions).stop.length) return 0;
  return stat ? arena.speedIn(arena.speedsOf(stat.speed)) : null;
}
const isRough = () => fight.arena?.rough === true;
/** Whose turn it is, as a word that no other turn has. */
const turnKey = () => `${fight.round}|${fight.combatants[fight.turn]?.id}`;
const dashed = (c) => fight.arenaDm?.dash?.id === c.id && fight.arenaDm.dash.turn === turnKey();
/** The feet of a turn of theirs: with a Dash, and on rough ground. Null when the app cannot read their speed. */
const feetOf = (c) => { const speed = speedOf(c); return speed === null ? null : arena.speedNow(speed, { rough: isRough(), dash: dashed(c) ? 1 : 0 }); };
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
  const it = arena.aimAt(fight.combatants, c.id, to.id, far, leftOf(c) ?? Infinity, hinders);
  if (!it) return null;
  const spared = arena.sparedBy(textsOf(c), what);
  return { ...it, far: it.far && !spared.long, held: it.held && !spared.close, half: it.half && !spared.cover && !coverSaid(to) };
}
/** How an attack of this foe at that one stands, aimAt() of core/arena.js, or null when the stage is off. */
export const look = (c, to, act) => aim(c, to, farOf(act), act && 'far' in act ? null : act?.name || '');
/** Half Cover for the target of it, as what it adds to Armor Class. */
export const coverOf = (c, to, act) => (look(c, to, act)?.half ? 2 : 0);

const PACK = /Advantage on (?:an )?attack rolls? against a creature if at least one of [^.]*allies is within 5 feet/i;
/** What bends an attack of theirs from where the two stand: { up: [why], down: [why] }. */
export function tilt(c, to, act) {
  const at = look(c, to, act);
  if (!at) return { up: [], down: [] };
  const way = attacksAgainst(condsOf(to))[at.near ? 'near' : 'far'];
  const pack = textsOf(c).some((t) => PACK.test(t || '')) && fight.combatants.some((x) => x.id !== c.id && sideOf(x) === sideOf(c) && canAct(x) && (to.on || []).includes(x.id));
  return { up: [way === 'advantage' && `${to.name} is ${condsOf(to).join(' and ')}`, pack && 'a friend beside the target'].filter(Boolean),
    down: [at.far && 'long range', at.held && `a foe on ${c.name}`, way === 'disadvantage' && `${to.name} is ${condsOf(to).join(' and ')}`].filter(Boolean) };
}
/** One small word for the button of an attack, or ''. That it reaches whoever it stands beside is said by its row. */
export function tag(c, to, act) {
  const at = look(c, to, act);
  if (!at) return '';
  return [at.short ? `${at.short} ft short` : at.far ? 'long range' : at.walked ? `after ${at.walked} ft` : (c.on || []).includes(to.id) ? '' : 'reaches', at.held && 'a foe on it', at.half && 'half cover'].filter(Boolean).join(', ');
}
/** Does it flank, by where they stand? Null when the stage cannot say. */
export const flanksNow = (c, to) => (isOn() && fight.started && to && arena.isPlaced(c) && arena.isPlaced(to) ? arena.flanks(fight.combatants, c, to) : null);
/** Are these two within 10 feet of each other? Null when the stage cannot say. */
export const besideNow = (a, b) => (isOn() && arena.isPlaced(a) && arena.isPlaced(b) ? arena.feet(a, b) <= 10 : null);

/* ---------- a blast ---------- */

const NO_COVER = /no benefit from (?:Half|cover)/i;
/**
 * Who stands in the area of a save: { area, spot, foes, friends, cover, ids }, or
 * null when the stage is off or nobody knows its area. `burst` is { by, text, range },
 * whoever makes it and the words it has. `at` is the row it is aimed at, and with
 * none it goes where it does best for them.
 */
export function blast({ by, text, range = null }, at = null) {
  const me = find(by);
  if (!isOn() || !fight.started || !me || !arena.isPlaced(me)) return null;
  const area = arena.areaIn(text, Number.isFinite(range) ? range : null);
  if (!area) return null;
  const to = at && find(at);
  const got = to && arena.isPlaced(to) ? { spot: to.at, ...arena.inBlast(fight.combatants, me, area, to.at) } : arena.bestSpot(fight.combatants, me, area);
  const from = area.range ? { at: got?.spot } : me;
  const ids = got ? [...got.foes, ...got.friends] : [];
  return { area, spot: got?.spot ?? null, foes: got?.foes || [], friends: got?.friends || [], ids, far: Boolean(to && area.range && Math.abs(to.at - me.at) > area.range),
    coverFor: (id) => !NO_COVER.test(text || '') && Boolean(got) && !coverSaid(find(id)) && arena.halfCover(fight.combatants, from, find(id)) };
}
/** Who of these has Half Cover from one that makes a save of them, with no area to it. */
export function covered(by, text, ids) {
  const me = find(by);
  if (!isOn() || !fight.started || !me || NO_COVER.test(text || '')) return [];
  return ids.filter((id) => find(id) && sideOf(find(id)) !== sideOf(me) && !coverSaid(find(id)) && arena.halfCover(fight.combatants, me, find(id)));
}
/** What keeps a friend of this caster safe in a blast, by its name on their sheet. */
export const sparing = (by) => { const hero = find(by) && heroOf(find(by)); return hero ? (sheetOf(hero).features || []).map((f) => f.name).filter((n) => /^(Careful Spell|Sculpt Spells)$/i.test(n)) : []; };

/** ", 35 ft" between two of them, for a list of names. Nothing where the stage is off. */
export const feetTo = (a, b) => (isOn() && arena.isPlaced(a) && arena.isPlaced(b) ? `, ${arena.feet(a, b)} ft` : '');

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
  const stuck = at.short && !at.walked ? `${c.name} is ${at.short} feet short of ${to.name}, and stays where they are: a foe is on them. Yours to say.` : '';
  if (at.rows === fight.combatants) { if (stuck) { noted(stuck, arena.placesOf(fight.combatants), c.id); return true; } return false; }
  const was = fight.combatants.map((x) => ({ ...x }));
  const before = arena.placesOf(fight.combatants);
  runner.placeRows(at.rows.map((r) => (r.id === c.id ? { ...r, walked: (c.walked || 0) + at.walked } : r)));
  if (at.walked) offer(c, was, noted(walkWords(c, to, at, left), before, c.id));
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
  const by = arena.strikesAt(was, fight.combatants, c.id, (x) => reachOfRow(x) || 5).map(find).filter((x) => x && canStrike(x));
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
    if (!ev || typeof ev.id !== 'string' || ev.fightId !== fight.fightId || !['attack', 'spell_cast'].includes(ev.type) || typeof ev.payload?.aim !== 'string') return false;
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
    const to = find(ev.payload.aim);
    // An aim counts at a row of this fight that stands against them, and nothing else does.
    const far = c && to && sideOf(c) !== sideOf(to) ? heroReach(c, ev) : null;
    if (!far) continue;
    // The strike in passing the DM gave them: they stand where they stood.
    const grant = grants.find((g) => g.by === c.id && g.on === to.id);
    if (grant) { grants = grants.filter((g) => g !== grant); continue; }
    const at = aim(c, to, far, ev.type === 'attack' ? ev.payload.weapon || '' : null);
    shots.push({ id: ev.id, to: to.id, cover: at?.half ? 2 : 0 });
    if (attackMoves(c, to, at)) moved = true;
  }
  fight.arenaDm = { ...fight.arenaDm, grants, shots: [...(fight.arenaDm.shots || []), ...shots].slice(-SHOTS_KEPT), heard: [...(fight.arenaDm.heard || []), ...fresh.map((ev) => ev.id)].slice(-HEARD_KEPT) };
  save();
  return moved;
}

/** Half Cover that row had against a hit of a player's that waits, as it was when they rolled: 0 or 2. */
export function coverWas(hitId, rowId) {
  const shot = isOn() && (fight.arenaDm?.shots || []).find((x) => hitId === x.id || hitId.startsWith(`${x.id}:`));
  return shot && shot.to === rowId && !coverSaid(find(rowId)) ? shot.cover : 0;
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
  fight.arenaDm = { ...fight.arenaDm, moves: fight.arenaDm.moves.filter((m) => m.id !== move.id), offers: (fight.arenaDm.offers || []).filter((o) => o.move !== move.id) };
  save();
}

function undo() {
  const last = fight.arenaDm?.moves?.at(-1);
  if (!last) return;
  runner.placeRows(arena.putBack(fight.combatants, last.before));
  fight.arenaDm = { ...fight.arenaDm, moves: fight.arenaDm.moves.slice(0, -1), offers: (fight.arenaDm.offers || []).filter((o) => o.move !== last.id) };
  save();
}

function turn(on) {
  remember({ on });
  fight.arena = { on, gap: gap(), ...(isRough() ? { rough: true } : {}) };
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
  fight.arena = { on: isOn(), gap: next, ...(isRough() ? { rough: true } : {}) };
  runner.placeRows(fight.combatants.map((c) => (moving.has(c.id) ? { ...c, at: c.at + by } : c)));
  // What stood under Undo was measured with the lines as they were, and so were the places Back would put back.
  if (fight.arenaDm) fight.arenaDm = { ...fight.arenaDm, moves: [] };
  runner.forgetPlaces();
  save();
}

/** Every foot costs two, for the whole fight. */
function setRough(on) { fight.arena = { on: isOn(), gap: gap(), ...(on ? { rough: true } : {}) }; save(); }
/** Whoever is up dashes: their speed again, this turn. */
function setDash(id, on) { fight.arenaDm = { ...fight.arenaDm, dash: on ? { id, turn: turnKey() } : null }; save(); }

/** As initiative is rolled: the stage of this fight, with everybody's feet back. */
runner.stage.begun = () => {
  if (!isOn()) return;
  fight.arena = { on: true, gap: gap(), ...(isRough() ? { rough: true } : {}) };
  fight.arenaDm = { moves: [], heard: [], since: Date.now() };
  settle();
  for (const c of fight.combatants) if (arena.isPlaced(c)) c.walked = 0;
};
runner.stage.heard = heard;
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
  const press = el('button', { class: 'act ghost small', type: 'button', 'data-keep': 'stage:switch', 'aria-pressed': String(on),
    title: 'The app keeps where everybody stands, in four places, and moves them as they attack. Range, cover and blasts count from there. Nothing is stopped by it.',
    onClick: () => { turn(!on); redraw(); } }, on ? 'Stage: on' : 'Stage: off');
  const pick = on ? el('select', { 'aria-label': 'Feet between the front lines', title: 'How many feet the two front lines stand apart', 'data-keep': 'stage:gap' },
    arena.GAPS.map((g) => el('option', { value: String(g), selected: g === gap() || null }, `${g} ft`))) : null;
  pick?.addEventListener('change', () => { setGap(Number(pick.value)); redraw(); });
  const rough = on ? el('button', { class: `act ${isRough() ? '' : 'ghost '}small`, type: 'button', 'data-keep': 'stage:rough', 'aria-pressed': String(isRough()),
    'aria-label': 'Rough ground', title: 'Rough ground: every foot costs two, for the whole fight', onClick: () => { setRough(!isRough()); redraw(); } }, 'Rough') : null;
  const last = on ? lastMove() : null;
  // Undo is here and not beside its words: these are in the list, and may be scrolled out of sight.
  return el('span', { class: 'stage-switch' }, last ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'stage:undo', 'data-press': `undo|${last.id}`,
    title: last.words, 'aria-label': `Undo: ${last.words}`, onClick: () => { undo(); redraw(); } }, 'Undo') : null, rough, pick, press);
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
  if (up && arena.isPlaced(up)) {
    rowOf.get(up.id)?.querySelector('.c-act')?.append(el('button', { class: `act ${dashed(up) ? '' : 'ghost '}small`, type: 'button', 'data-keep': 'stage:dash', 'aria-pressed': String(dashed(up)),
      'aria-label': `${up.name} dashes`, title: 'Their speed once more, this turn', onClick: () => { setDash(up.id, !dashed(up)); redraw(); } }, 'Dash'));
  }
  return el('section', { class: 'order lanes', 'aria-label': 'The stage' },
    top.length ? el('div', { class: 'lanes-top' }, top) : null,
    el('div', { class: 'lanes-row' }, arena.PLACES.map((place) => {
      const here = fight.combatants.filter((c) => arena.isPlaced(c) && arena.placeOf(c, gap()) === place);
      return el('div', { class: `lane is-${place}${here.length ? '' : ' is-empty'}`, role: 'group', 'aria-label': arena.PLACE_NAMES[place] },
        el('h5', { class: 'lane-head' }, arena.PLACE_NAMES[place]), here.map((c) => rowOf.get(c.id)));
    })));
}
