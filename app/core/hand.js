/**
 * Giving, from a screen's side: to whom, through which door, and what this
 * device does itself.
 *
 * At a table the server does all of it and this only asks. With no table open
 * the fight is on one screen, so that screen is the clock. With no server
 * either, core/giving.js decides here. Fetched with the first effect.
 */

import { changeRecord, db } from './db.js';
import { getState, inTurn, setState } from './store.js';
import { logAfter } from './events.js';
import { settleDeathSaves } from './engine.js';
import * as session from './session.js';
import * as g from './giving.js';
import { given, nowOver } from './owed.js';
import { worldDay } from './worldtime.js';

const random = () => Math.random().toString(36).slice(2, 12);
/** One name for one act. Kept through every retry, so that it happens once. */
export const newAct = () => `a-${Date.now().toString(36)}-${random()}${random()}`;

/** What the clock and the door need of a fight, and the page of who is in it. The rows' own business stays here. */
export const bare = (f) => f && { fightId: f.fightId, started: f.started, round: f.round, turn: f.turn,
  combatants: (f.combatants || []).map((c) => ({ id: c.id, kind: c.kind || (c.characterId ? 'pc' : null), name: c.name, side: c.side || null, characterId: c.characterId || null,
    concentrating: c.concentrating || null, concentrationId: c.concentrationId || null, concentrationLast: c.concentrationLast || null })) };

const table = () => session.isOpen();

/**
 * Solo Combat's fight as {fight, keep}: `keep` takes the effects on its rows,
 * and {row id: what else changes on it}.
 * It lives in the store, so Play reaches its foes as well.
 */
export function combatRows() {
  const e = getState().encounter;
  return { fight: { fightId: e?.id, started: Boolean(e?.started), round: e?.round || 0, turn: e?.turn || 0,
    combatants: e?.combatants || [], effects: e?.effects },
  keep(effects, rows = {}) {
    const { encounter: now } = getState();
    if (now) setState({ encounter: { ...now, effects, combatants: (now.combatants || []).map((c) => (rows[c.id] ? { ...c, ...rows[c.id] } : c)) } });
  } };
}

/** The fight whose clock ticked last on this screen: { by, fight, keep }. */
let shown = null;
/** The fight on this device when no table is open, with the way to its rows, or null. */
function here() {
  if (table()) return null;
  if (shown && shown.by !== 'combat') return shown;
  const rows = combatRows();
  return g.running(rows.fight) ? rows : null;
}
export const shownFight = () => here()?.fight || null;
const oneByOne = inTurn();

/** Read every hero again: others' records moved, and this tab may not hear of it. */
export async function readHeroes() {
  const characters = await db.list('characters');
  const { character } = getState();
  setState({ characters, ...(character ? { character: characters.find((c) => c.id === character.id) || character } : {}) });
}

/** The same after the clock moved, with a word about each hero it ended something for. */
async function readAndSay() {
  const { characters: was = [], characterId } = getState();
  await readHeroes();
  const say = await import('../ui/components/effects.js').catch(() => null);
  say?.tellMoved(...getState().characters.map((c) => [was.find((x) => x.id === c.id), c,
    c.id === characterId ? '' : `${c.name || 'Unnamed'}: `]));
}

const tell = async (lines) => {
  for (const l of lines) await logAfter(l.type, l.payload, { characterId: l.characterId });
};

/** Settle the heroes on this device. True when one changed. */
async function settleLocal(fight, was, day = null, timed = true) {
  await g.catalogue();
  const all = await db.list('characters');
  const heroes = (id) => all.find((c) => c.id === id);
  let moved = false;
  // Twice: what is on somebody may be about to go, when its giver is settled.
  for (const stop of [false, true]) for (const [i, hero] of all.entries()) {
    if (day && hero.campaignId && hero.campaignId !== day.campaign) continue;
    if (!g.settleHero(hero, fight, heroes, was, day?.day ?? null, timed, stop).hero) continue;
    let lines = [];
    // eslint-disable-next-line no-await-in-loop
    all[i] = await changeRecord('characters', hero, (c) => {
      const s = g.settleHero(c, fight, heroes, was, day?.day ?? null, timed, stop);
      lines = s.lines;
      return s.hero || c;
    });
    // eslint-disable-next-line no-await-in-loop
    await tell(lines);
    moved = true;
  }
  if (moved) await readAndSay();
  return moved;
}

/** With no server: a hero let go of a spell, or a campaign's day moved. */
export const settleHere = (kind, now) => oneByOne(() => settleLocal(bare(shownFight()), null,
  kind === 'campaigns' && Number.isInteger(now.day) ? { campaign: now.id, day: worldDay(now) } : null, Boolean(here())));

/** A foe who can take no action by what is on them lets go of their spell too. */
const keepRows = ({ fight, keep }, effects) => keep(effects, g.stopRows({ ...fight, effects }));

let last = '';
/**
 * The clock of a fight that is only on this screen, asked after every redraw.
 * `keep` takes the effects on its rows, and {row id: what else changes on it}.
 * True when a hero changed.
 */
export function tick(by, fight, keep) {
  if (table() || (!g.running(fight) && shown?.by !== by)) return false;
  return oneByOne(async () => {
    const { characters = [] } = getState();
    const now = bare(fight);
    const held = characters.map((c) => [c.id, c.concentration, c.concentrationId, c.concentrationLast?.held, c.toGive, (c.effects || []).length]);
    const key = JSON.stringify([by, now, held, fight.effects]);
    if (key === last) return false;
    last = key;
    const was = shown && bare(shown.fight);
    const put = (effects, rows) => { if (shown?.by === by) shown.fight.effects = effects; keep(effects, rows); };
    shown = g.running(now) ? { by, fight: { ...now, effects: fight.effects }, keep: put } : null;
    const heroes = (id) => characters.find((c) => c.id === id);
    await g.catalogue();
    if (fight.effects) keepRows({ fight, keep: put }, g.settleRows(fight.effects, now, heroes, was));
    // The end of a fight is said also when nobody has anything: the server knows it from here.
    if (shown && !characters.some((c) => c.effects?.length || c.concentrationClock || c.concentrationId || c.toGive)) return false;
    // With what lies on the rows: a foe may be the only one here who has a hero's spell.
    const all = { ...now, effects: fight.effects };
    if (db.mode !== 'server') return settleLocal(all, was);
    const { changed } = await db.give({ do: 'clock', fight: all, was });
    if (changed?.length) await readAndSay();
    return Boolean(changed?.length);
  });
}

/**
 * What an act changes for its giver: it is owed no more, the time of the spell
 * they hold runs from now, and whoever plays alone says how long that is.
 * (hero) => {hero, lines}.
 */
const handedOver = (ask, entry, fight, bearers, day) => (giver) => ({
  lines: nowOver(giver.toGive?.find?.((x) => x?.act === ask.act)).map((e) => ({ ...e, characterId: giver.id })),
  hero: given(ask.time ? g.lasting(giver, { ...day, ...entry }, fight, bearers)
    : g.started(giver, entry, fight, bearers, day), ask.act),
});

/** {day} of the campaign somebody plays in, or of their giver's. */
async function daysOf(giver) {
  const camps = await db.list('campaigns');
  return (hero) => {
    const camp = camps.find((c) => c.id === (hero.campaignId || giver?.campaignId));
    return Number.isInteger(camp?.day) ? { day: worldDay(camp) } : {};
  };
}

/** Lay it on heroes kept on this device: all that the act changes is kept, or none of it. */
async function giveLocal(ask, fight) {
  const was = new Map((await db.list('characters')).map((c) => [c.id, c]));
  const now = new Map(was);
  const giver = was.get(ask.by) || null;
  const { entry, spec } = await g.entryFor(ask, giver, (fight?.combatants || []).find((c) => c.id === ask.by));
  const dayOf = await daysOf(giver);
  const heads = ask.to.map((t) => `hero:${t.hero}`);
  let lines = [];
  if (giver) {
    const out = handedOver(ask, entry, fight, heads, dayOf(giver))(giver);
    now.set(giver.id, out.hero);
    ({ lines } = out);
  }
  const gone = g.endsOthers(entry, spec, heads);
  for (const [id, hero] of gone ? now : []) {
    const out = g.without(hero, (e) => gone(`hero:${id}`, e));
    now.set(id, out.hero);
    lines.push(...out.off.map((e) => ({ type: 'effect_ended', characterId: id, payload: { name: e.name, from: e.from?.name, why: 'again' } })));
  }
  const names = ask.to.map(({ hero: id }, i) => {
    const hero = now.get(id);
    if (!hero) throw Object.assign(new Error('Somebody you picked is not here any more.'), { refused: true });
    const out = g.stopped(g.layOnHero(hero, { ...dayOf(hero), ...entry, id: `${ask.act}-${i}` }, fight));
    now.set(id, out.hero);
    lines.push(...out.lines, ...(id === ask.by ? []
      : [{ type: 'effect_gained', characterId: id, payload: { name: entry.name, from: entry.from.name } }]));
    return hero.name || 'somebody';
  });
  await db.putTogether([...now].filter(([id, hero]) => hero !== was.get(id)).map(([, hero]) => ['characters', hero]), []);
  await tell(lines);
  if (giver) await tell([{ type: 'effect_given', characterId: ask.by, payload: { name: entry.name, to: names } }]);
}

/** Hit points to heroes kept on this device: as healed() in tools/giving.py has it. */
async function healLocal({ by, to, amount, name }) {
  const done = [];
  for (const t of to) {
    let got = 0;
    // eslint-disable-next-line no-await-in-loop
    const hero = await changeRecord('characters', await db.get('characters', t.hero), (c) => {
      const was = Number(c.hp?.current);
      if (!Number.isFinite(was)) { got = 0; return c; }
      const now = Math.max(was, Math.min(t.max || Infinity, was + amount));
      got = now - was;
      return settleDeathSaves({ ...c, hp: { ...c.hp, current: now } });
    });
    done.push({ name: hero.name || 'somebody', amount: got });
    const from = t.hero !== by && getState().characters.find((c) => c.id === by)?.name;
    // eslint-disable-next-line no-await-in-loop
    if (got) await tell([{ type: 'healed', characterId: t.hero, payload: { target: hero.name, amount: got, with: name, ...(from ? { from } : {}) } }]);
  }
  return { ok: true, healed: done };
}

/**
 * Do one act: { act, do, key | own, by, to: [{hero} | {row}], level, amount, choice, time, on, effect }.
 * `rows` is {fight, keep} for a fight that is only on this screen; left out, it
 * is the one this device knows of. Throws what the server said; lost on the way,
 * the same ask can be sent again.
 */
export async function hand(ask, rows = null) {
  ask.act ||= newAct();
  if (table()) {
    const out = await db.give(ask);
    await readHeroes();
    return out;
  }
  const at = rows || here();
  const fight = at && bare(at.fight);
  const effects = at?.fight.effects || {};
  const keep = (next) => {
    if (!at) throw Object.assign(new Error('That fight is over.'), { refused: true });
    keepRows(at, next);
  };
  if (ask.do === 'heal') {
    // With no table the rows of a fight are another screen's: heroes only.
    const out = db.mode === 'server' ? await db.give({ ...ask, fight }) : await oneByOne(() => healLocal(ask));
    await readHeroes();
    return out;
  }
  if (ask.do !== 'give') {
    const { hero, row } = ask.on;
    if (row) {
      keep({ ...effects, [row]: g.rowWithout(effects[row], ask.effect, fight, row) });
      return { ok: true };
    }
    if (db.mode === 'server') await db.give({ ...ask, fight });
    else {
      let off = [];
      let lost = [];
      await changeRecord('characters', await db.get('characters', hero), (c) => {
        const out = g.without(c, (e) => e.id === ask.effect, ask.do === 'use' ? null : fight);
        const end = g.stopped(out.hero);
        off = out.off;
        lost = end.lines;
        return end.hero;
      });
      await tell(lost);
      await tell(off.map((e) => ({ type: 'effect_ended', characterId: hero,
        payload: { name: e.name, from: e.from?.name, why: ask.do === 'use' ? 'used' : 'hand' } })));
    }
    await readHeroes();
    return { ok: true };
  }
  // A hero's row is the hero.
  const to = ask.to.map((t) => {
    const who = t.row && fight?.combatants.find((c) => c.id === t.row)?.characterId;
    return who && getState().characters.some((c) => c.id === who) ? { hero: who } : t;
  });
  const heroes = to.filter((t) => t.hero);
  const feet = to.filter((t) => t.row).map((t) => t.row);
  if (heroes.length) {
    if (db.mode === 'server') await db.give({ ...ask, to: heroes, fight });
    else {
      await oneByOne(() => giveLocal({ ...ask, to: heroes }, fight));
      await settleHere('characters');
    }
  }
  if (feet.length) {
    const giver = getState().characters.find((c) => c.id === ask.by) || null;
    const { entry, spec } = await g.entryFor(ask, giver, fight?.combatants.find((c) => c.id === ask.by));
    if (giver && (entry.hold || giver.toGive?.some((x) => x.act === ask.act))) {
      let lines = [];
      const day = (await daysOf(giver))(giver);
      await changeRecord('characters', giver, (c) => { const out = handedOver(ask, entry, fight, feet, day)(c); ({ lines } = out); return out.hero; });
      await tell(lines);
    }
    keep(g.layOnRows({ ...fight, effects }, feet, entry, spec));
  }
  await readHeroes();
  return { ok: true };
}

/** What a rest ends: an hour goes by, or eight, and what waits for the rest. */
export const restEnds = (kind) => (e) => (e.time?.rest ? e.time.rest === 'short' || kind === 'long'
  : g.minutes(e) <= (kind === 'long' ? 480 : 60));
