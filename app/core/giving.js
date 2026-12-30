/**
 * Laying effects on somebody, for play with no server to decide it: heroes
 * kept on this device, and the foes of a fight that is only on this screen.
 *
 * The same rules as tools/giving.py, which explains them and is the one that
 * counts at a table. tests/test_v37_given.py gives both the same cases, so a
 * change here is a change there. Fetched when the first effect is given.
 */

import { compendiumWithCustom, dataFile, db } from './db.js';
import { asHolder, fromHolder } from './combatant.js';
import { conditionEnds, endConcentration, NEEDS_YOU_AWAKE, upAgain } from './engine.js';
import { bringing, conditionsNow, counting, rulesNow, sound } from './given.js';
import * as live from './live.js';
import { before, behind, head, nowOver } from './owed.js';
import { effectsOf } from './spellwork.js';

export { conditionsNow, counting, rulesNow };

const whole = (n, least = 0) => (Number.isFinite(n) ? Math.max(least, Math.trunc(n)) : least);
const no = (words) => { throw Object.assign(new Error(words), { refused: true }); };
const IDLE = ['Incapacitated', 'Paralyzed', 'Petrified', 'Stunned', 'Unconscious'];

/* ---------- the fight's clock ---------- */

export const running = (f) => Boolean(f?.started && f.fightId && f.combatants?.length);
const now = (f) => [Math.max(1, whole(f.round)), whole(f.turn)];
/** Where in the order: a row's id, or "hero:" and the hero's. -1 for nobody. */
export const rowAt = (f, who) => (who ? f.combatants.findIndex((c) => c.id === who
  || (c.characterId && `hero:${c.characterId}` === who)) : -1);
function place(f, ends) {
  const at = rowAt(f, ends.of);
  // Whoever it was timed by has left. Their place in the order stays.
  return at >= 0 ? at : Math.min(whole(ends.place), f.combatants.length);
}

/** Is that moment of the fight behind us? */
export function past(f, ends) {
  const [r, t] = now(f);
  const i = place(f, ends);
  return r > ends.round || (r === ends.round && (ends.when === 'end' ? t > i : t >= i));
}

export function roundsLeft(f, ends) {
  const [r, t] = now(f);
  const i = place(f, ends);
  return Math.max(0, ends.round - r + (t < i || (t === i && ends.when === 'end') ? 1 : 0));
}

let list = null;
let own = null;
live.subscribe(['custom-spells'], () => { own = null; });

/** What the spells the DM made lay on somebody, by key. None when they cannot be read: the book's effects do not wait for them. */
async function madeEffects() {
  try {
    const some = (await db.list('custom-spells')).length;
    // With no server nobody tells this page that a spell was changed.
    if (db.mode !== 'server') own = null;
    return some ? effectsOf(await compendiumWithCustom('spells')) : {};
  } catch { own = null; return {}; }
}

/** The list of effects by key: the book's, which does not change while the app is open, and those of made spells, which may. */
export async function catalogue() {
  const book = (await dataFile('effects.json')).effects;
  own ||= madeEffects();
  const mine = await own;
  list = Object.keys(mine).length ? { ...book, ...mine } : book;
  return list;
}

export const giverOf = (e) => (e.from?.hero ? `hero:${e.from.hero}` : e.from?.row || null);

export function anchor(e, fight, bearer) {
  const time = e.time || {};
  const r = whole(fight.round, 1);
  const t = Math.min(whole(fight.turn), fight.combatants.length - 1);
  const ends = (at, when, more) => ({ fight: fight.fightId, round: r + more, when, place: at, of: fight.combatants[at].id });
  const n = e.left || time.rounds;
  if (n) return ends(t, 'start', whole(n, 1));
  if (time.turn !== 'start' && time.turn !== 'end') return null;
  if (time.of === 'this') return ends(t, time.turn, 0);
  const who = rowAt(fight, time.of === 'bearer' ? bearer : giverOf(e));
  const at = who < 0 ? t : who;
  return ends(at, time.turn, (t < at ? 0 : 1) + whole(time.more));
}

const summed = (type) => (effects) => counting(effects).flatMap((e) => e.rules || [])
  .reduce((n, r) => n + (r.type === type ? whole(r.value) : 0), 0);
const hpGiven = summed('hp_max');
const hpLess = summed('hp_less');

/** The maximum stays at 1 or more. `hp.under` is how much of a bite was not taken for that, so that no more comes back than went. */
function keepHp(hero, before, ended, back) {
  const more = hpGiven(hero.effects) - hpGiven(before);
  const less = hpLess(hero.effects) - hpLess(before);
  if (!(more || less) || !hero.hp) return;
  hero.hp = { ...hero.hp };
  const { hp } = hero;
  const now = whole(hp.current);
  const under = hp.max === 1 ? Math.max(0, whole(hp.under)) : 0;
  delete hp.under;
  if (Number.isFinite(hp.max)) {
    const top = hp.max - under + more - less;
    hp.max = Math.max(1, top);
    if (top < 1 && hpLess(hero.effects)) hp.under = 1 - top;
  }
  if (more > 0) {
    hp.current = now + (back.length ? back.reduce((n, e) => n + whole(e.over?.lost), 0) : more);
    if (now <= 0 && hp.current > 0) hero.deathSaves = upAgain(hero.deathSaves);
  }
  // A lower maximum takes hit points along, and gives none back when it ends.
  if ((less > 0 || under) && Number.isFinite(hp.max)) hp.current = Math.min(whole(hp.current), hp.max);
  if (more >= 0) return;
  hp.current = Math.min(now, Number.isFinite(hp.max) ? hp.max : now);
  const one = ended.find((e) => (e.rules || []).some((r) => r.type === 'hp_max'));
  if (one) one.over.lost = now - hp.current;
}

/** Does the giver still keep it? Null: they may yet say "I still have it". */
function holds(hold, heroes, fight) {
  const row = hold.by.startsWith('hero:') ? null : (fight?.combatants || []).find((c) => c.id === hold.by);
  const who = hold.by.startsWith('hero:') ? heroes(hold.by.slice(5)) : row && asHolder(row);
  if (!who) return false;
  const spell = who.concentration;
  const back = behind(who).find(([id]) => id === hold.id);
  if (back) return back[1] || null;
  // A page from before 3.7 casts the next spell and leaves the id of the last.
  if (spell) return head(who) === hold.id && (hold.spell ?? spell) === spell;
  return head(who) === hold.id ? null : false;
}

const LENGTH = ['time', 'ends', 'left', 'day'];
/** The new time of one that was over, when its caster said that the spell was extended, or
 *  null. Only for one that had it as long as the spell, and once: _extended() in giving.py. */
function extended(e, heroes) {
  if (!e.hold?.by.startsWith('hero:')) return null;
  const [clock] = sound([heroes(e.hold.by.slice(5))?.concentrationClock]);
  const longer = clock?.longer;
  if (!longer || clock.id !== e.hold.id || !clock.time || JSON.stringify(longer) === JSON.stringify(e.longer)
    || (e.over.why !== 'concentration' && later(longer, e))) return null;
  // The day is the bearer's own, and it goes on from the one it ended on.
  const day = e.over.day ?? e.day;
  return { ...Object.fromEntries(['time', 'ends', 'left'].filter((k) => k in clock).map((k) => [k, clock[k]])), longer,
    ...(day === undefined ? {} : { day }) };
}

export function minutes({ time = {} }) {
  if (time.minutes) return time.minutes;
  return time.rounds || time.turn ? 1 : Infinity;
}

function settle(effects, bearer, fight, heroes, was = null, day = null, timed = true) {
  const out = [];
  const ended = [];
  const back = [];
  for (const one of sound(effects)) {
    const e = structuredClone(one);
    const had = e.over;
    const more = had && extended(e, heroes);
    if (more) { for (const k of LENGTH) delete e[k]; Object.assign(e, structuredClone(more)); }
    let { ends } = e;
    if (timed && ends && !(running(fight) && fight.fightId === ends.fight)) {
      if (had?.why === 'time') continue;
      delete e.ends;
      if (e.time?.turn) {
        if (!had) { e.over = { why: 'time' }; ended.push(e); }
        continue;
      }
      if (running(was) && was.fightId === ends.fight) e.left = Math.max(1, roundsLeft(was, ends));
      ends = null;
    }
    if (timed && !ends && running(fight) && rowAt(fight, bearer) >= 0) {
      ends = anchor(e, fight, bearer);
      if (ends) { e.ends = ends; delete e.left; }
    }
    let why = ends && (timed ? past(fight, ends) : had?.why === 'time') ? 'time' : null;
    if (e.hold) {
      const held = holds(e.hold, heroes, fight);
      if (held === false && had?.why === 'concentration') continue;
      if (!held) why ||= 'concentration';
    }
    if (!why && day !== null && e.day !== undefined) {
      const gone = Math.round((day - e.day) * 1440);
      if (gone > 0 && gone >= minutes(e)) {
        if (had?.why === 'day' && day > (had.day ?? day)) continue;
        why = 'day';
      }
    } else if (!why && had?.why === 'day') why = 'day';
    if (why) {
      if (!had) { e.over = { why, ...(why === 'day' ? { day } : {}) }; ended.push(e); }
    } else if (had) {
      back.push({ ...e });
      delete e.over;
    }
    out.push(e);
  }
  return { out, ended, back };
}

function aftermath(effects, ended, back, fight, bearer) {
  const gone = new Set(back.map((e) => `${e.id}-after`));
  const out = effects.filter((e) => !gone.has(e.id));
  // A turn of nothing is a turn of a fight: with none, it is over before anybody asks.
  if (!running(fight) || rowAt(fight, bearer) < 0) return out;
  for (const e of ended) {
    const spec = list?.[e.after];
    if (!spec || out.some((x) => x.id === `${e.id}-after`)) continue;
    const one = { ...fromList(e.after, spec, {}), id: `${e.id}-after`, from: e.from || {}, at: e.at, ...(e.unmet ? { unmet: true } : {}) };
    one.ends = anchor(one, fight, bearer);
    out.push(one);
  }
  return out;
}

const line = (type, hero, e, more = {}) => ({ type, characterId: hero.id, payload: { name: e.name, from: e.from?.name, ...more } });

const letGo = (who, why, end, more) => ({ ...end.hero,
  concentrationLast: { ...end.hero.concentrationLast, id: `${who.concentrationId || who.concentration}-${why}`, ...more } });

/** At 0 hit points it would have ended all the same, so no turn taken back brings it. */
function nothingBack(hero) {
  if (sound(hero.effects).some((e) => e.calmed)) hero = { ...hero, effects: sound(hero.effects).map(({ calmed: _, ...e }) => e) };
  const { by, ...last } = hero.concentrationLast || {};
  return typeof by === 'string' && by.endsWith('-after') ? { ...hero, concentrationLast: last } : hero;
}

/** A turn of nothing had broken their concentration and their Rage, and it never came: Haste is on them again. */
function givenBack(hero) {
  if (hero.hp?.current === 0) return nothingBack(hero);
  const all = sound(hero.effects);
  for (const { id, calmed, over } of all) if (calmed && !over && !all.some((e) => e.id === `${id}-after`)) {
    const effects = sound(hero.effects).map((e) => { if (e.id !== id) return e; const { calmed: _, ...rest } = e; return rest; });
    const still = Object.fromEntries(Object.entries(calmed).filter(([k]) => hero.toggles?.[k] === NEEDS_YOU_AWAKE[k]));
    hero = { ...hero, effects, toggles: { ...hero.toggles, ...still } };
  }
  const { by, on: spell, held, due } = hero.concentrationLast || {};
  if (hero.concentration || !spell || typeof by !== 'string' || !by.endsWith('-after') || sound([hero.concentrationClock])[0]?.over) return hero;
  const lies = (id) => all.find((e) => e.id === id);
  const cause = lies(by.slice(0, -6));
  if (lies(by) || !cause || cause.over) return hero;
  return { ...hero, concentration: spell, concentrationId: held ?? null, concentrationLast: null,
    concentrationSaves: due?.length ? { on: spell, due } : null };
}

/** Who can take no action by what is on them keeps no concentration and no Rage, whoever brought it. */
export function stopped(hero) {
  hero = givenBack(hero);
  const lines = [];
  for (const down of conditionsNow(hero.effects).filter((c) => IDLE.includes(c))) {
    const end = conditionEnds(hero, down);
    const by = bringing(hero.effects, down)[0]?.id;
    const calmed = Object.fromEntries(Object.entries(hero.toggles || {}).filter(([k, v]) => end.hero.toggles[k] !== v));
    hero = end.events.length ? letGo(hero, 'condition', end, { by }) : end.hero;
    // What a turn of nothing ended is written on Haste: it comes back with it.
    if (Object.keys(calmed).length) hero = { ...hero, effects: sound(hero.effects).map((e) => (by === `${e.id}-after` ? { ...e, calmed } : e)) };
    lines.push(...end.events.map((e) => ({ ...e, characterId: hero.id })));
  }
  return { hero, lines };
}

/** The time of the spell they concentrate on, from now, or null when the list does not
 *  say it, and only its level when it needs no concentration from that slot on. */
function newClock(hero, level) {
  const name = hero.concentration;
  const [key, spec] = Object.entries(list || {}).find(([, s]) => s.name === name && s.concentration) || [];
  if (!spec) return null;
  if (!isHeld(spec, level)) return { id: hero.concentrationId, name, level };
  const time = (spec.longer || []).findLast(([at]) => whole(level) >= at)?.[1] || spec.time || {};
  return { id: hero.concentrationId, name, key, ...(level ? { level } : {}), time: { ...time } };
}

/** The row by which this fight is the clock of what they hold: their own, or of
 *  somebody in it who has it from them. Undefined: it is the fight of others. */
const timedBy = (hero, id, fight, heroes) => (running(fight) ? fight.combatants : []).find((c) => c.characterId === hero.id
  || sound((c.characterId && heroes(c.characterId)?.effects) || fight.effects?.[c.id])
    .some((e) => e.hold?.by === `hero:${hero.id}` && e.hold.id === id))?.id;

/**
 * A spell of a minute is over after a minute, also for its caster: then there
 * is nothing left to give. The clock that ended it says so (`ended`), and stays
 * when the note of it was read: a turn taken back gives it back.
 */
function spellTime(hero, fight, was, day, timed, heroes) {
  const { concentration: spell, concentrationId: id } = hero;
  const last = hero.concentrationLast;
  let [clock] = sound([hero.concentrationClock]);
  if (spell && id && !(clock?.id === id && clock.name === spell && clock.time)) {
    const same = clock?.id === id && clock.name === spell ? clock : {};
    clock = newClock(hero, same.level);
    // Its time once more, also when that was the DM's.
    if (clock?.time && same.longer) Object.assign(clock, { time: { ...(same.longer.time || clock.time) }, longer: same.longer });
  } else if (!clock || clock.id !== (spell ? id : last ? last.held : clock.ended && clock.id)) clock = null;
  const untimed = clock?.time ? null : clock;
  const { out, back } = settle(clock?.time ? [clock] : [], timedBy(hero, clock?.id, fight, heroes), fight, () => null, was, day, timed);
  clock = out[0] || untimed;
  if (clock) hero = { ...hero, concentrationClock: clock };
  else if ('concentrationClock' in hero) { hero = { ...hero }; delete hero.concentrationClock; }
  if (spell && clock?.over) {
    const end = endConcentration(hero, 'time');
    return { hero: { ...letGo(hero, 'time', end), concentrationClock: { ...clock, ended: true } }, lines: end.events.map((e) => ({ ...e, characterId: hero.id })) };
  }
  if (back.length && !spell && clock.ended && (last?.why ?? 'time') === 'time') {
    delete clock.ended;
    return { hero: { ...hero, concentration: clock.name, concentrationId: clock.id, concentrationLast: null }, lines: [] };
  }
  return { hero, lines: [] };
}

/** What waited longer than the turn it was cast in is `late`, and back in that turn it
 *  waits again. For good it ends with the fight, a new day, or when the casting in its
 *  place is itself over. */
function waited(hero, fight, day, timed, heroes) {
  const there = behind(hero).map(([id]) => id);
  const lines = [];
  if (!Array.isArray(hero.toGive)) return { hero, lines };
  const toGive = hero.toGive.filter((x) => x && typeof x === 'object').map((x) => {
    const old = before(x);
    if (!old?.concentration) return x;
    let since = x.since?.fight && Number.isFinite(x.since.round) ? x.since : null;
    const here = timed && running(fight) && (since ? since.fight === fight.fightId : timedBy(hero, head(old), fight, heroes) !== undefined);
    let is = x.was ? 'was' : 'late';
    if (!there.includes(head(old)) || day !== null || (timed && since && !here)) is = null;
    else if (here) {
      since ||= { fight: fight.fightId, round: now(fight)[0], of: fight.combatants[Math.min(now(fight)[1], fight.combatants.length - 1)].id };
      is = past(fight, { ...since, when: 'end' }) ? 'late' : 'was';
    }
    if (is !== 'was') lines.push(...nowOver(x).map((e) => ({ ...e, characterId: hero.id })));
    const { was, late, since: _, ...rest } = x;
    return is ? { ...rest, [is]: old, ...(since ? { since } : {}) } : rest;
  });
  return { hero: { ...hero, toGive }, lines };
}

/** The casting they concentrate on, when it is of this spell and the time of it is known. */
const casting = (hero, spec) => (spec.concentration && hero?.concentration === spec.name && hero.concentrationClock?.name === spec.name
  && hero.concentrationClock.id === hero.concentrationId ? hero.concentrationClock : null);

/** { hero, lines }, or hero null when nothing moved. Without `stop` nobody lets go
 *  yet by what is on them: it may be about to go, when the giver is settled. */
export function settleHero(hero, fight, heroes, was = null, day = null, timed = true, stop = true) {
  if (!hero.effects?.length && !hero.concentration && !hero.concentrationClock && !hero.toGive?.length) return { hero: null, lines: [] };
  const bearer = `hero:${hero.id}`;
  const own = spellTime(hero, fight, was, day, timed, heroes);
  const over = waited(own.hero, fight, day, timed, heroes);
  let now = over.hero;
  let lines = [...own.lines, ...over.lines];
  if (hero.effects?.length) {
    const self = now;
    const { out, ended, back } = settle(hero.effects, bearer, fight, (id) => (id === hero.id ? self : heroes(id)), was, day, timed);
    now = { ...now, effects: aftermath(out, ended, back, fight, bearer) };
    keepHp(now, hero.effects, ended, back);
    lines = [...ended.map((e) => line('effect_ended', hero, e, { why: e.over.why })),
      ...back.map((e) => line('effect_back', hero, e)), ...lines];
  }
  const end = stop ? stopped(now) : { hero: now, lines: [] };
  if (JSON.stringify(end.hero) === JSON.stringify(hero)) return { hero: null, lines: [] };
  return { hero: end.hero, lines: [...lines, ...end.lines] };
}

export function settleRows(rows, fight, heroes, was = null) {
  const out = {};
  for (const [id, effects] of Object.entries(rows || {})) {
    if (!fight?.combatants?.some((c) => c.id === id)) continue;
    const s = settle(effects, id, fight, heroes, was);
    const now = aftermath(s.out, s.ended, s.back, fight, id);
    if (now.length) out[id] = now;
  }
  return out;
}

/** stopped() for the rows of a fight: {row id: what changes on it}. */
export function stopRows(fight) {
  const out = {};
  for (const c of fight.combatants || []) {
    if (!(c.concentrating || c.concentrationLast) || !fight.effects?.[c.id]) continue;
    const { hero } = stopped({ ...asHolder(c), effects: fight.effects[c.id] });
    if ((hero.concentration || null) !== (c.concentrating || null)) out[c.id] = fromHolder(hero);
  }
  return out;
}

/* ---------- the list ---------- */

function valueOf(v, level, amount) {
  if (v === 'amount') return amount;
  return Array.isArray(v) ? (v.findLast(([at]) => at <= level) || v[0])[1] : v;
}

export function fromList(key, spec, ask) {
  const least = whole(spec.level);
  const level = ask.level ?? least;
  if (!Number.isInteger(level) || level < least || level > (least ? 9 : 0)) no('No slot like that casts it.');
  const span = spec.amount;
  const amount = span ? ask.amount ?? span[0] : undefined;
  if (span && (!Number.isInteger(amount) || amount < span[0] || amount > span[1])) no(`That is from ${span[0]} to ${span[1]}.`);
  if (span && spec.dice && !spec.dice.includes(amount)) no('There is no die like that.');
  const pick = spec.choices?.find((c) => c.key === ask.choice);
  if (spec.choices && !pick) no(`Say which for ${spec.name}.`);
  const out = { key, name: pick ? `${spec.name}: ${pick.label}` : spec.name,
    time: { ...((spec.longer || []).findLast(([at]) => level >= at)?.[1] || pick?.time || spec.time || {}) },
    rules: [...(spec.rules || []), ...(pick?.rules || [])].map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k,
      k === 'value' || k === 'base' ? valueOf(v, level, amount) : k === 'dice' ? String(v).replace('amount', String(amount)) : v]))),
    says: (pick?.says || spec.says || '').replace('{amount}', String(amount)) };
  if (least) out.level = level;
  if (span) out.amount = amount;
  for (const k of ['harm', 'one', 'after', 'group', 'free']) if (spec[k]) out[k] = spec[k];
  if (pick?.group) out.group = pick.group;
  if (spec.spell || spec.magic) out.magic = true;
  return out;
}

/** The die or number their class level gives, or null when it is not theirs to say. */
export function byLevel(spec, giver) {
  const level = spec.byLevel && (giver?.classes || []).find((c) => c.class === spec.byLevel.class)?.level;
  return level >= 1 ? valueOf(spec.byLevel.steps, level) : null;
}

/** Does whoever fails the save of the casting get it? Marked by hand from each spell's words; a made spell says it lays it on a foe. */
export const byTheSave = (key, spec) => Boolean(spec?.harm && spec.spell && !spec.choices && !spec.amount && (spec.onFail || String(key).startsWith('spell:')));

/** Does it last only while the caster concentrates? Bestow Curse from a level 5 slot does not. */
export const isHeld = (spec, level) => Boolean(spec.concentration) && !(spec.freeFrom && whole(level) >= spec.freeFrom);

export const mostTargets = (spec, level) => valueOf(spec.targets || 1, whole(level)) + whole(spec.perSlot) * Math.max(0, whole(level) - whole(spec.level));

const STRENGTH = ['name', 'says', 'rules', 'level', 'amount', 'from', 'unmet'];
/** Whose it is, and whose hold it hangs on. */
const GIVER = ['from', 'unmet', 'hold', 'longer'];

/** About how many minutes it has. */
const span = ({ time = {}, left }) => (left || time.rounds ? (left || time.rounds) * 0.1
  : { short: 60, long: 480 }[time.rest] || (time.turn ? 0.1 : time.minutes || Infinity));

function later(old, e) {
  if (old.ends && e.ends && old.ends.fight === e.ends.fight) {
    const by = [old.ends.round - e.ends.round, whole(old.ends.place) - whole(e.ends.place), (old.ends.when === 'end') - (e.ends.when === 'end')];
    return (by.find(Boolean) || 0) > 0;
  }
  const gone = old.day !== undefined && e.day !== undefined ? (e.day - old.day) * 1440 : 0;
  return span(old) - gone > span(e);
}

/** The same spell again: the stronger of the two, and the later end, but for a time
 *  the DM said (`said`), which counts as long as it is that casting. */
function better(old, e) {
  if (old.over || old.name !== e.name || e.key.startsWith('own:') || old.hold?.id !== e.hold?.id) return e;
  const power = (whole(old.level) - whole(e.level)) || (whole(old.amount) - whole(e.amount));
  const keep = [...(power > 0 ? STRENGTH : []), ...(!e.said && ((old.said && old.hold) || later(old, e)) ? [...LENGTH, 'said'] : [])];
  return { ...Object.fromEntries(Object.entries(e).filter(([k]) => !keep.includes(k))),
    ...Object.fromEntries(keep.filter((k) => k in old).map((k) => [k, old[k]])) };
}

const lowers = (e) => (e.rules || []).reduce((n, r) => n + (r.type === 'hp_less' ? whole(r.value) : 0), 0);
/** The new bite with the old one in it, and with the later end of the two. It is from the last
 *  who bit, but one whom the players know stands before one they have not met. */
function added(old, e) {
  const keep = [...(later(old, e) ? LENGTH : []), ...(e.unmet && !old.unmet ? GIVER : [])];
  return { ...Object.fromEntries(Object.entries(e).filter(([k]) => !keep.includes(k))), ...Object.fromEntries(keep.filter((k) => k in old).map((k) => [k, old[k]])),
    rules: [...e.rules.filter((r) => r.type !== 'hp_less'), { type: 'hp_less', value: Math.min(999, lowers(old) + lowers(e)) }] };
}

/** One from the same giver takes its place, and any other of which they can have only one.
 *  What lowers the maximum adds up, whoever bit. */
function lay(effects, e) {
  const bites = lowers(e) > 0;
  const twin = (x) => x.key === e.key && (Boolean(e.one) || (bites && lowers(x) > 0) || (giverOf(x) === giverOf(e) && x.from?.name === e.from.name));
  const all = sound(effects);
  const now = all.filter(twin).reduce((one, old) => (bites && lowers(old) && !old.over ? added : better)(old, one), e);
  return [...all.filter((x) => !twin(x)), now];
}

/** It ends at a moment of this fight, if the bearer is in one. What comes with its end keeps that. */
function timedIn(entry, fight, bearer) {
  const e = structuredClone(entry);
  if (e.ends && !(running(fight) && fight.fightId === e.ends.fight)) delete e.ends;
  const ends = running(fight) && !e.ends && rowAt(fight, bearer) >= 0 ? anchor(e, fight, bearer) : null;
  if (ends) { e.ends = ends; delete e.left; }
  return e;
}

/** The giver, whose clock now has what a gift knows of it: `day` is {day} of their campaign. */
export function started(giver, entry, fight, bearers, day) {
  const id = giver.concentrationId;
  if (!id || entry.hold?.id !== id) return giver;
  let [clock] = sound([giver.concentrationClock]);
  if (!(clock?.id === id && clock.time)) clock = newClock(giver, entry.level);
  if (!clock?.time) return giver;
  return { ...giver, concentrationClock: timedIn({ ...day, ...clock }, fight,
    running(fight) && [`hero:${giver.id}`, ...bearers].find((who) => rowAt(fight, who) >= 0)) };
}

/** The same after the DM said how long these have it: the spell goes on as long as the longest. */
export function lasting(giver, entry, fight, bearers) {
  giver = started(giver, entry, fight, bearers, 'day' in entry ? { day: entry.day } : {});
  let clock = giver.concentrationClock;
  if (!clock?.time || entry.hold?.id !== giver.concentrationId) return giver;
  for (const who of bearers) {
    const e = timedIn(entry, fight, who);
    const left = clock.ends && running(fight) && clock.ends.fight === fight.fightId
      ? { ...clock, left: Math.max(1, roundsLeft(fight, clock.ends)) } : clock;
    if (later(e, left)) {
      const keys = e.time?.turn ? ['ends', 'left'] : LENGTH;
      clock = { ...Object.fromEntries(Object.entries(clock).filter(([k]) => !keys.includes(k))),
        ...Object.fromEntries(keys.filter((k) => k in e).map((k) => [k, e[k]])), ...(e.time?.turn ? {} : { said: true }) };
    }
  }
  return { ...giver, concentrationClock: clock };
}

/** Which effects on others a new casting ends: (bearer, e) => bool, or null. See ends_others() in giving.py. */
export function endsOthers(entry, spec, targets) {
  const giver = giverOf(entry);
  if (!spec.single || !giver) return null;
  return (bearer, e) => e.key === entry.key && !(targets.includes(bearer) && giverOf(e) === giver)
    && (spec.single === 'pair' ? targets.includes(bearer) || targets.includes(giverOf(e)) : giverOf(e) === giver);
}

/**
 * The entry for what was asked, from this giver: {entry, spec}. Whoever plays
 * alone is their own DM, so they may make one up. The screen asks for nothing
 * the server would refuse; the server is where that matters.
 */
export async function entryFor(ask, giver, row) {
  const all = await catalogue();
  const spec = ask.own ? { targets: 60 } : all[ask.key];
  if (!spec) no('No effect has that name.');
  const owed = giver?.toGive?.find?.((x) => x?.act === ask.act);
  if (owed?.held && owed.held !== giver.concentrationId) no(`You are not concentrating on ${owed.name} any more.`);
  const clock = casting(giver, spec);
  if (clock?.over) no(`The time of ${spec.name} has run out. Cast it again to give it.`);
  if (clock?.level) ask = { ...ask, level: clock.level };
  const grown = byLevel(spec, giver);
  if (grown !== null) ask = { ...ask, amount: grown };
  const entry = ask.own ? { ...ask.own, key: `own:${ask.own.name.trim().toLowerCase()}`, rules: ask.own.rules || [] }
    : fromList(ask.key, spec, ask);
  if (ask.time || ask.own) entry.time = ask.time || {};
  if (ask.time) entry.said = true;
  if (clock?.longer) entry.longer = clock.longer;
  entry.id = ask.act;
  entry.at = new Date().toISOString();
  entry.from = giver ? { name: giver.name || 'somebody', hero: giver.id } : row ? { name: row.name, row: row.id } : { name: 'the DM', dm: true };
  const holder = giver || (row && asHolder(row));
  if (isHeld(spec, entry.level) && holder?.concentration === spec.name) {
    entry.hold = { by: giver ? `hero:${giver.id}` : row.id, id: holder.concentrationId || spec.name, spell: spec.name };
    // Whoever gets it later has it as long as the first.
    if (clock && !ask.time) for (const k of LENGTH) if (clock[k] !== undefined) entry[k] = clock[k];
  }
  return { entry, spec };
}

/** The fight's effects with this one laid on these rows. */
export function layOnRows(fight, ids, entry, spec = {}) {
  const gone = endsOthers(entry, spec, ids) || (() => false);
  const out = Object.fromEntries(Object.entries(fight.effects || {}).map(([id, list_]) => [id, sound(list_).filter((e) => !gone(id, e))]));
  ids.forEach((id, i) => { out[id] = lay(out[id], timedIn({ ...entry, id: `${entry.id}-r${i}` }, fight, id)); });
  return out;
}

export function layOnHero(hero, entry, fight) {
  const e = timedIn(entry, fight, `hero:${hero.id}`);
  const now = { ...hero, effects: lay(hero.effects, e) };
  keepHp(now, hero.effects, [], []);
  for (const r of e.rules) if (r.type === 'temp_hp') now.hp = { ...now.hp, temp: Math.max(whole(now.hp?.temp), whole(r.value)) };
  return now;
}

/**
 * Without these entries, and with hit points as they are then. For a rest, and
 * "Take it off". `off` are those that counted: of one that had ended already
 * that was said. In a fight what follows them comes: a turn of nothing after Haste.
 */
export function without(hero, gone, fight = null) {
  const all = sound(hero.effects);
  const off = all.filter((e) => gone(e) && !e.over).map((e) => ({ ...e, over: { why: 'hand' } }));
  if (!all.some(gone)) return { hero, off };
  const now = { ...hero, effects: aftermath(all.filter((e) => !gone(e)), off, [], fight, `hero:${hero.id}`) };
  keepHp(now, all, off, []);
  return { hero: now, off };
}

/** The same on a row. */
export function rowWithout(effects, id, fight, row) {
  const all = sound(effects);
  return aftermath(all.filter((e) => e.id !== id), all.filter((e) => e.id === id && !e.over), [], fight, row);
}
