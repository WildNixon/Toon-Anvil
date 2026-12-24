/**
 * Laying effects on somebody, for play with no server to decide it: heroes
 * kept on this device, and the foes of a fight that is only on this screen.
 *
 * The same rules as tools/giving.py, which explains them and is the one that
 * counts at a table. tests/test_v37_given.py gives both the same cases, so a
 * change here is a change there. Fetched when the first effect is given.
 */

import { dataFile } from './db.js';
import { asHolder } from './combatant.js';
import { counting } from './given.js';

export { counting };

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
/** The list of effects by key. Kept: it does not change while the app is open. */
export async function catalogue() {
  list ||= (await dataFile('effects.json')).effects;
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

const hpGiven = (effects) => counting(effects).flatMap((e) => e.rules || [])
  .reduce((n, r) => n + (r.type === 'hp_max' ? whole(r.value) : 0), 0);

function keepHp(hero, before, ended, back) {
  const more = hpGiven(hero.effects) - before;
  if (!more || !hero.hp) return;
  hero.hp = { ...hero.hp };
  const { hp } = hero;
  const now = whole(hp.current);
  if (Number.isFinite(hp.max)) hp.max = Math.max(1, hp.max + more);
  if (more > 0) {
    hp.current = now + (back.length ? back.reduce((n, e) => n + whole(e.over?.lost), 0) : more);
    if (now <= 0 && hp.current > 0) hero.deathSaves = { successes: 0, failures: 0 };
    return;
  }
  hp.current = Math.min(now, Number.isFinite(hp.max) ? hp.max : now);
  const one = ended.find((e) => (e.rules || []).some((r) => r.type === 'hp_max'));
  if (one) one.over.lost = now - hp.current;
}

/** Does the giver still keep it? Null: they may yet say "I still have it". */
function holds(hold, heroes, fight) {
  const by = String(hold.by || '');
  const row = by.startsWith('hero:') ? null : (fight?.combatants || []).find((c) => c.id === by);
  const who = by.startsWith('hero:') ? heroes(by.slice(5)) : row && asHolder(row);
  if (!who) return false;
  if (who.concentration && (who.concentrationId || who.concentration) === hold.id) return true;
  const last = who.concentrationLast || {};
  return !who.concentration && (last.held || last.on) === hold.id ? null : false;
}

export function minutes({ time = {} }) {
  if (time.minutes) return time.minutes;
  return time.rounds || time.turn ? 1 : Infinity;
}

function settle(effects, bearer, fight, heroes, was = null, day = null, timed = true) {
  const out = [];
  const ended = [];
  const back = [];
  for (const one of effects || []) {
    const e = structuredClone(one);
    const had = e.over;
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
    let why = null;
    if (e.hold) {
      const held = holds(e.hold, heroes, fight);
      if (held === false && had?.why === 'concentration') continue;
      if (!held) why = 'concentration';
    }
    if (!why && ends && (timed ? past(fight, ends) : had?.why === 'time')) why = 'time';
    if (!why && day !== null && Number.isInteger(e.day)) {
      const gone = (day - e.day) * 1440;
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
  for (const e of ended) {
    const spec = list?.[e.after];
    if (!spec || out.some((x) => x.id === `${e.id}-after`)) continue;
    const one = { ...fromList(e.after, spec, {}), id: `${e.id}-after`, from: e.from || {}, at: e.at };
    if (running(fight) && rowAt(fight, bearer) >= 0) one.ends = anchor(one, fight, bearer);
    out.push(one);
  }
  return out;
}

const line = (type, hero, e, more = {}) => ({ type, characterId: hero.id, payload: { name: e.name, from: e.from?.name, ...more } });

/** { hero, lines }, or hero null when nothing moved. */
export function settleHero(hero, fight, heroes, was = null, day = null, timed = true) {
  if (!hero.effects?.length) return { hero: null, lines: [] };
  const bearer = `hero:${hero.id}`;
  const { out, ended, back } = settle(hero.effects, bearer, fight, heroes, was, day, timed);
  const now = { ...hero, effects: aftermath(out, ended, back, fight, bearer) };
  if (!ended.length && JSON.stringify(now.effects) === JSON.stringify(hero.effects)) return { hero: null, lines: [] };
  keepHp(now, hpGiven(hero.effects), ended, back);
  return { hero: now, lines: [...ended.map((e) => line('effect_ended', hero, e, { why: e.over.why })),
    ...back.map((e) => line('effect_back', hero, e))] };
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
  for (const k of ['harm', 'one', 'after']) if (spec[k]) out[k] = spec[k];
  return out;
}

/** The die or number their class level gives, or null when it is not theirs to say. */
export function byLevel(spec, giver) {
  const level = spec.byLevel && (giver?.classes || []).find((c) => c.class === spec.byLevel.class)?.level;
  return level >= 1 ? valueOf(spec.byLevel.steps, level) : null;
}

/** Does it last only while the caster concentrates? Bestow Curse from a level 5 slot does not. */
export const isHeld = (spec, level) => Boolean(spec.concentration) && !(spec.freeFrom && whole(level) >= spec.freeFrom);

export const mostTargets = (spec, level) => valueOf(spec.targets || 1, whole(level)) + whole(spec.perSlot) * Math.max(0, whole(level) - whole(spec.level));

const lay = (effects, e) => [...(effects || []).filter((x) => !(x.key === e.key && giverOf(x) === giverOf(e) && x.from?.name === e.from.name)), e];

/**
 * The entry for what was asked, from this giver: {entry, spec}. Whoever plays
 * alone is their own DM, so they may make one up. The screen asks for nothing
 * the server would refuse; the server is where that matters.
 */
export async function entryFor(ask, giver, row) {
  const all = await catalogue();
  const spec = ask.own ? { targets: 60 } : all[ask.key];
  if (!spec) no('No effect has that name.');
  const grown = byLevel(spec, giver);
  if (grown !== null) ask = { ...ask, amount: grown };
  const entry = ask.own ? { ...ask.own, key: `own:${ask.own.name.trim().toLowerCase()}`, rules: ask.own.rules || [] }
    : fromList(ask.key, spec, ask);
  if (ask.time || ask.own) entry.time = ask.time || {};
  entry.id = ask.act;
  entry.at = new Date().toISOString();
  entry.from = giver ? { name: giver.name || 'somebody', hero: giver.id } : row ? { name: row.name, row: row.id } : { name: 'the DM', dm: true };
  const holder = giver || (row && asHolder(row));
  if (isHeld(spec, entry.level) && holder?.concentration === spec.name) {
    entry.hold = { by: giver ? `hero:${giver.id}` : row.id, id: holder.concentrationId || spec.name };
  }
  return { entry, spec };
}

/** The fight's effects with this one laid on these rows. */
export function layOnRows(fight, ids, entry) {
  const out = { ...(fight.effects || {}) };
  ids.forEach((id, i) => {
    const one = { ...structuredClone(entry), id: `${entry.id}-r${i}` };
    const ends = running(fight) ? anchor(one, fight, id) : null;
    out[id] = lay(out[id], ends ? { ...one, ends } : one);
  });
  return out;
}

export function layOnHero(hero, entry, fight) {
  const bearer = `hero:${hero.id}`;
  const e = structuredClone(entry);
  const ends = running(fight) && rowAt(fight, bearer) >= 0 ? anchor(e, fight, bearer) : null;
  if (ends) e.ends = ends;
  const now = { ...hero, effects: lay(hero.effects, e) };
  keepHp(now, hpGiven(hero.effects), [], []);
  for (const r of e.rules) if (r.type === 'temp_hp') now.hp = { ...now.hp, temp: Math.max(whole(now.hp?.temp), whole(r.value)) };
  return now;
}

/** Held or stunned by it, they lose what they concentrate on themselves. */
export const knocksOut = (entry) => entry.rules.find((r) => r.type === 'condition' && IDLE.includes(r.condition))?.condition;

/** Without these entries, and with hit points as they are then. For a rest, and "Take it off". */
export function without(hero, gone) {
  const off = (hero.effects || []).filter(gone).map((e) => ({ ...e, over: { why: 'hand' } }));
  if (!off.length) return { hero, off };
  const now = { ...hero, effects: hero.effects.filter((e) => !gone(e)) };
  keepHp(now, hpGiven(hero.effects), off, []);
  return { hero: now, off };
}
