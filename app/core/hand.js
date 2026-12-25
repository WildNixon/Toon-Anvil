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
import { conditionEnds } from './engine.js';
import * as session from './session.js';
import * as g from './giving.js';

const random = () => Math.random().toString(36).slice(2, 12);
/** One name for one act. Kept through every retry, so that it happens once. */
export const newAct = () => `a-${Date.now().toString(36)}-${random()}${random()}`;

/** What the clock and the door need of a fight, and the page of who is in it. The rows' own business stays here. */
const bare = (f) => f && { fightId: f.fightId, started: f.started, round: f.round, turn: f.turn,
  combatants: (f.combatants || []).map((c) => ({ id: c.id, name: c.name, side: c.side || null, characterId: c.characterId || null,
    concentrating: c.concentrating || null, concentrationId: c.concentrationId || null, concentrationLast: c.concentrationLast || null })) };

const table = () => session.isOpen();

/**
 * Solo Combat's fight as {fight, keep}: `keep` takes the effects on its rows.
 * It lives in the store, so Play reaches its foes as well.
 */
export function combatRows() {
  const e = getState().encounter;
  return { fight: { fightId: e?.id, started: Boolean(e?.started), round: e?.round || 0, turn: e?.turn || 0,
    combatants: e?.combatants || [], effects: e?.effects },
  keep(effects) { const { encounter } = getState(); if (encounter) setState({ encounter: { ...encounter, effects } }); } };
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
  for (const hero of all) {
    if (day && hero.campaignId && hero.campaignId !== day.campaign) continue;
    if (!g.settleHero(hero, fight, heroes, was, day?.day ?? null, timed).hero) continue;
    let lines = [];
    // eslint-disable-next-line no-await-in-loop
    await changeRecord('characters', hero, (c) => {
      const s = g.settleHero(c, fight, heroes, was, day?.day ?? null, timed);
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
  kind === 'campaigns' && Number.isInteger(now.day) ? { campaign: now.id, day: now.day } : null, Boolean(here())));

let last = '';
/**
 * The clock of a fight that is only on this screen, asked after every redraw.
 * `keep` takes the effects on its rows. True when a hero changed.
 */
export function tick(by, fight, keep) {
  if (table() || (!g.running(fight) && shown?.by !== by)) return false;
  return oneByOne(async () => {
    const { characters = [] } = getState();
    const now = bare(fight);
    const held = characters.map((c) => [c.id, c.concentration, c.concentrationId, c.concentrationLast?.held, (c.effects || []).length]);
    const key = JSON.stringify([by, now, held, fight.effects]);
    if (key === last) return false;
    last = key;
    const was = shown && bare(shown.fight);
    const put = (effects) => { if (shown?.by === by) shown.fight.effects = effects; keep(effects); };
    shown = g.running(now) ? { by, fight: { ...now, effects: fight.effects }, keep: put } : null;
    const heroes = (id) => characters.find((c) => c.id === id);
    await g.catalogue();
    if (fight.effects) put(g.settleRows(fight.effects, now, heroes, was));
    if (!characters.some((c) => c.effects?.length)) return false;
    if (db.mode !== 'server') return settleLocal(now, was);
    const { changed } = await db.give({ do: 'clock', fight: now, was });
    if (changed?.length) await readAndSay();
    return Boolean(changed?.length);
  });
}

/** Lay it on heroes kept on this device. */
async function giveLocal(ask, fight) {
  const ids = ask.to.map((t) => t.hero);
  const giver = ask.by ? await db.get('characters', ask.by) : null;
  const { entry } = await g.entryFor(ask, giver, (fight?.combatants || []).find((c) => c.id === ask.by));
  const names = [];
  const camp = giver?.campaignId && await db.get('campaigns', giver.campaignId).catch(() => null);
  if (Number.isInteger(camp?.day)) entry.day = camp.day;
  for (const [i, id] of ids.entries()) {
    const one = { ...entry, id: `${ask.act}-${i}` };
    let lost = [];
    // eslint-disable-next-line no-await-in-loop
    const now = await changeRecord('characters', await db.get('characters', id), (c) => {
      const laid = g.layOnHero(c, one, fight);
      const out = g.knocksOut(one) ? conditionEnds(laid, g.knocksOut(one)) : { hero: laid, events: [] };
      lost = out.events;
      return out.hero;
    });
    names.push(now.name || 'somebody');
    // eslint-disable-next-line no-await-in-loop
    await tell([...lost.map((e) => ({ ...e, characterId: id })), ...(id === ask.by ? []
      : [{ type: 'effect_gained', characterId: id, payload: { name: one.name, from: one.from.name } }])]);
  }
  if (giver) await tell([{ type: 'effect_given', characterId: ask.by, payload: { name: entry.name, to: names } }]);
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
    at.keep(next);
  };
  if (ask.do !== 'give') {
    const { hero, row } = ask.on;
    if (row) {
      keep({ ...effects, [row]: (effects[row] || []).filter((e) => e.id !== ask.effect) });
      return { ok: true };
    }
    if (db.mode === 'server') await db.give({ ...ask, fight });
    else {
      let off = [];
      await changeRecord('characters', await db.get('characters', hero), (c) => {
        const out = g.without(c, (e) => e.id === ask.effect);
        off = out.off;
        return out.hero;
      });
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
    else await giveLocal({ ...ask, to: heroes }, fight);
  }
  if (feet.length) {
    const giver = getState().characters.find((c) => c.id === ask.by) || null;
    const { entry } = await g.entryFor(ask, giver, fight?.combatants.find((c) => c.id === ask.by));
    keep(g.layOnRows({ ...fight, effects }, feet, entry));
  }
  await readHeroes();
  return { ok: true };
}

/** What a rest ends: an hour goes by, or eight, and what waits for the rest. */
export const restEnds = (kind) => (e) => (e.time?.rest ? e.time.rest === 'short' || kind === 'long'
  : g.minutes(e) <= (kind === 'long' ? 480 : 60));
