/**
 * MOVES - what the factions of a campaign do while the heroes look elsewhere.
 *
 *   campaign.moves = {
 *     seed,      the engine's own chance. Not the campaign's seed, which every
 *                player is sent for the weather
 *     every,     how many days one turn is, 7 unless the DM says otherwise
 *     size,      how many steps a plan has
 *     last,      the last day that was worked out
 *     n,         how many turns were worked out; `again`, how often this one was
 *     powers: { [factionId]: { aim, strength, plan, folk, acted } }
 *             A faction out of a book has a `power` of its own, which stands until
 *             there is one here (core/book-world.js)
 *     party:  { [factionId]: 'helped' | 'crossed' }   since the last turn, as the
 *             DM says it. Without a word of theirs the quests say it
 *     counted: { [questId]: state }   the ends of quests a turn has reckoned with
 *     stood:  { [factionId]: standing }  as the last turn left it. What a talk, a
 *             clock or the DM moved since is what the party did to them
 *     open:   [offer]                                 the last turn's
 *     news:   [{ id, day, factionId, regionId, line, hook, rumour, lay?, told? }]
 *             what was kept, for the table: core of modes/dm/news.js. Newest first
 *   }
 *   offer = { id, factionId, kind, day, line, why, roll?, rumour: { text, true },
 *             hook, regionId, lay?: an effect as giving.js takes the DM's own, fight?: { folk, difficulty }, effects: [],
 *             state: 'open' | 'kept' | 'left', did?: [], questId?, fightId? }
 *   effect = { k: 'plan' | 'strength', id, by } | { k: 'standing', id, by }
 *          | { k: 'price', id, by } | { k: 'hold', id: region, to: faction }
 *          | { k: 'tie', id, to, words, feeling }
 *
 * AN OFFER IS NOT WHAT HAPPENED. A turn changes nothing but this field. What
 * the DM keeps happens: its numbers move in the same save, and its line is an
 * event of the timeline, hidden from players. What the DM leaves never was, and
 * the next turn is worked from what is, so the world goes the DM's way.
 *
 * A MOVE IS A CHECK, as at the table: d20 plus the faction's strength against
 * a difficulty, or against the other side's d20. The party having helped them
 * is advantage and having crossed them is disadvantage.
 *
 * A QUEST names whom it helps and whom it crosses (`helpsId`, `crossesId`).
 * Done, it did both. Failed, the ones it was for are let down, and the ones it
 * was against have nothing to complain of. It counts once, in the next turn,
 * whichever screen or clock ended it: the turn reads the quests, and nobody has
 * to tell it. Opened again before that, it never counted.
 *
 * THE SAME CAMPAIGN GIVES THE SAME TURN: chance comes from `seed`, the turn and
 * the faction, never from the clock. Everything that changes a campaign here
 * works on the one it is given and may run twice, as changeCampaign() asks.
 *
 * PLAYERS are sent nothing of it: redact_campaign in tools/table.py takes the
 * whole field out.
 */

import { seededRng } from './rng.js';
import { changeCampaign, currentRegion } from './campaign.js';
import { CR_XP, encounterBudget, fightDifficulty } from './rules2024.js';
import { db } from './db.js';
import { isShownPage, longHash, newPage, newPart, partsOf, removePage } from './pages.js';
import { questIsOver, questStart, stateOf } from './quests.js';
import { tiesOf } from './ties.js';
import * as W from './moves-words.js';

export { AIMS, STRENGTHS } from './moves-words.js';

export const EVERY = [3, 7, 10, 14, 30];
export const SIZES = [4, 6, 8];
/** Who a faction can send into a fight: the creature types of the bestiary. */
export const FOLK = ['humanoid', 'undead', 'fiend', 'fey', 'elemental', 'construct', 'giant', 'dragon', 'aberration', 'celestial', 'monstrosity', 'beast', 'plant'];
/** More than this at once is a list nobody reads. The others move next turn. */
export const MOST_AT_ONCE = 5;

const list = (x) => (Array.isArray(x) ? x : []);
const int = (n, least, most, other) => (Number.isInteger(n) ? Math.max(least, Math.min(most, n)) : other);
const held = (n) => Math.max(-10, Math.min(10, n));
const has = (table, key) => Object.prototype.hasOwnProperty.call(table, key);
const todayOf = (c) => Number(c.day) || 1;

/* ------------------------------------------------------------------ */
/* reading it                                                          */
/* ------------------------------------------------------------------ */

export const isOn = (c) => Boolean(c?.moves && typeof c.moves === 'object');
export const everyOf = (c) => int(c.moves?.every, 1, 60, 7);
export const sizeOf = (c) => int(c.moves?.size, 2, 12, 6);
export const offersOf = (c) => list(c?.moves?.open).filter((o) => o && typeof o === 'object');

export const NEWS_MOST = 20;
export const newsOf = (c) => list(c?.moves?.news).filter((x) => x && typeof x === 'object' && typeof x.id === 'string');
/** What goes on in a region: what was kept there in the last turns, or happened nowhere in particular. Nothing that is still to come. */
export const newsIn = (c, regionId) => newsOf(c).filter((x) => (x.regionId || null) === (regionId || null)
  && Number(x.day) <= todayOf(c) && Number(x.day) > todayOf(c) - 3 * everyOf(c));
/** What waits for the DM: lines without an answer, and whether the days of the next turn are over. */
export const waitsOf = (c) => (isOn(c) ? { open: offersOf(c).filter((o) => o.state === 'open').length, over: nextTurn(c).come } : { open: 0, over: false });

/** What a faction is to the engine, whether or not the DM has said. */
export function powerOf(c, id) {
  // What a book said of it stands until the DM or a turn says otherwise.
  const p = (has(c.moves?.powers || {}, id) && c.moves.powers[id]) || list(c.factions).find((f) => f?.id === id)?.power || {};
  return { aim: has(W.AIMS, p.aim) ? p.aim : 'power', strength: int(p.strength, 0, 5, 2),
    plan: int(p.plan, 0, sizeOf(c) - 1, 0), folk: FOLK.includes(p.folk) ? p.folk : 'humanoid', acted: int(p.acted, 0, 1e6, 0) };
}

/** The days the next turn is about: { from, to, come, early }. `come`: all of them are over. */
export function nextTurn(c) {
  const last = int(c.moves?.last, -1e6, 1e6, todayOf(c) - 1);
  const [from, to] = [last + 1, last + everyOf(c)];
  // One turn ahead can be prepared, and no more than one.
  return { from, to, come: to <= todayOf(c), early: from > todayOf(c) + everyOf(c) - 1 };
}

/** How `id` feels about the other factions: Map(id -> -2 to 2), from ties on either end. */
export function feelingsOf(c, id) {
  const out = new Map();
  const note = (other, feeling) => {
    if (other === id || !list(c.factions).some((f) => f?.id === other)) return;
    // A grudge outweighs a friendship.
    const was = out.get(other);
    out.set(other, was === undefined ? feeling : Math.min(was, feeling) < 0 ? Math.min(was, feeling) : Math.max(was, feeling));
  };
  for (const f of list(c.factions)) {
    for (const t of tiesOf(f)) {
      if (t.to.kind !== 'factions') continue;
      if (f.id === id) note(t.to.id, Number(t.feeling) || 0);
      else if (t.to.id === id) note(f.id, Number(t.feeling) || 0);
    }
  }
  return out;
}

/**
 * What the party did to the factions since the last turn: Map(id -> { what:
 * 'helped' | 'crossed' | null, quests: [{ id, name, did }], stood?: how far their
 * standing moved, said }). `said` is
 * the DM's own word, which goes before the quests. One that was helped and
 * crossed by as many is as it was, like a roll with both.
 */
export function deedsOf(c, quests = []) {
  const out = new Map();
  const at = (id) => { if (!out.has(id)) out.set(id, { what: null, quests: [], said: false }); return out.get(id); };
  for (const q of quests) {
    const state = stateOf(q);
    if (!questIsOver(q) || q._error || c.moves?.counted?.[q.id] === state) continue;
    const name = String(q.name || 'a quest');
    for (const [id, did] of [[q.helpsId, state === 'done' ? 'helped' : 'crossed'], [q.crossesId, state === 'done' ? 'crossed' : null]]) {
      if (did && list(c.factions).some((f) => f?.id === id)) at(id).quests.push({ id: q.id, name, did, failed: state === 'failed' });
    }
  }
  // A talk that went well, a clock that struck: whatever moved it, the party's name went up or down with them.
  for (const f of list(c.factions)) {
    const was = f?.id && has(c.moves?.stood || {}, f.id) ? c.moves.stood[f.id] : null;
    const moved = Number.isFinite(was) ? (Number(f.standing) || 0) - was : 0;
    if (moved) at(f.id).stood = moved;
  }
  for (const d of out.values()) {
    const sum = d.quests.reduce((n, q) => n + (q.did === 'helped' ? 1 : -1), 0) + Math.sign(d.stood || 0);
    d.what = sum > 0 ? 'helped' : sum < 0 ? 'crossed' : null;
  }
  for (const [id, what] of Object.entries(c.moves?.party || {})) if (what) Object.assign(at(id), { what, said: true });
  return out;
}

/** These ends have counted. One that was opened again may count again. */
function count(c, quests) {
  const now = new Map(quests.filter((q) => questIsOver(q) && (q.helpsId || q.crossesId)).map((q) => [q.id, stateOf(q)]));
  c.moves.counted = Object.fromEntries(now);
  c.moves.stood = Object.fromEntries(list(c.factions).filter((f) => f?.id).map((f) => [f.id, Number(f.standing) || 0]));
}

/* ------------------------------------------------------------------ */
/* a turn                                                              */
/* ------------------------------------------------------------------ */

const link = (kind, x) => (/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(x.id) && !x.id.includes('..')
  ? `[${String(x.name || 'No name').replace(/\[/g, '(').replace(/\]/g, ')').replace(/\n/g, ' ')}](${kind}/${x.id})` : String(x.name || 'No name'));

function say(words, { f, o, region }) {
  const place = region ? link('places', region) : '';
  const out = words.replace(/\{(f|o|in|r|who)\}/g, (_, k) => ({
    f: f ? link('factions', f) : 'Somebody', o: o ? link('factions', o) : 'another side',
    in: place ? ` in ${place}` : '', r: place || 'these parts',
    who: f?.public ? link('factions', f) : 'somebody' })[k]);
  return out.replace(/(^|[.?!] )(\p{Ll})/gu, (_, a, b) => a + b.toUpperCase());
}

/** Players may not have heard of a region out of a book. */
const known = (names) => ({ ...names, region: names.region?.shown === false ? null : names.region });

function rumourOf(rng, table, names) {
  const honest = rng.float() < 0.6;
  return { text: say(rng.pick([].concat(table[honest])), known(names)), true: honest };
}

/** A d20 as at the table. `lean` 1 is advantage, -1 disadvantage. */
function d20(rng, lean = 0) {
  const dice = lean ? [rng.die(20), rng.die(20)] : [rng.die(20)];
  return { dice, nat: lean > 0 ? Math.max(...dice) : Math.min(...dice), lean };
}

/** Against a difficulty. A natural 20 always does and a natural 1 never. */
function check(rng, bonus, dc, lean) {
  const r = d20(rng, lean);
  const total = r.nat + bonus;
  return { ...r, bonus, total, dc, ok: r.nat === 20 || (r.nat !== 1 && total >= dc), by: total - dc };
}

function weighted(rng, rows) {
  let at = rng.float() * rows.reduce((n, [, w]) => n + w, 0);
  for (const [what, w] of rows) { at -= w; if (at < 0) return what; }
  return rows[rows.length - 1][0];
}

/** One faction's move. It reads the campaign as it stands and changes nothing. */
function moveOf(c, f, rng, deeds) {
  const me = powerOf(c, f.id);
  const size = sizeOf(c);
  const others = list(c.factions).filter((x) => x?.id && x.id !== f.id);
  const feels = feelingsOf(c, f.id);
  const enemies = others.filter((x) => feels.get(x.id) < 0 && powerOf(c, x.id).strength > 0);
  const strangers = others.filter((x) => !feels.get(x.id));
  const standing = Number(f.standing) || 0;
  const lean = { helped: 1, crossed: -1 }[deeds.get(f.id)?.what] || 0;
  // Whoever wants a rival broken and has none picks the strongest there is.
  if (!enemies.length && me.aim === 'war' && others.length) {
    enemies.push([...others].sort((a, b) => powerOf(c, b.id).strength - powerOf(c, a.id).strength || a.id.localeCompare(b.id))[0]);
  }
  const regions = list(c.regions).filter((r) => r?.id);
  const here = currentRegion(c);
  // Half of what happens, happens where the heroes can hear of it.
  let region = regions.length ? (here && rng.float() < 0.5 ? here : rng.pick(regions)) : null;
  // And what it does elsewhere, it does at home as often as not.
  const own = regions.filter((r) => r.heldBy === f.id);
  if (own.length && region !== here && rng.float() < 0.5) region = rng.pick(own);

  // Nobody sets a price that is as high, or as low, as people will bear.
  const price = Number(region?.priceMod) || 1;
  const down = ['faith', 'order'].includes(me.aim);
  const kind = me.strength === 0 ? 'recruit' : weighted(rng, [
    ['plan', 6],
    ['recruit', (5 - me.strength) / 2.5],
    ['strike', enemies.length ? (me.aim === 'war' ? 3.5 : 1.5) : 0],
    ['squeeze', region && (down ? price > 0.75 : price < 1.3) ? { wealth: 2, power: 1, order: 1 }[me.aim] || 0.4 : 0],
    ['court', strangers.length && me.aim !== 'war' ? 0.8 : 0],
    ['party', Math.abs(standing) >= 3 ? 1.5 : 0.5],
  ]);
  const why = [];
  if (lean) why.push(lean > 0 ? 'the party helped them' : 'the party crossed them');
  const made = (o, more) => ({ factionId: f.id, kind, regionId: region?.id || null, why, effects: [], ...more, names: { f, o, region } });

  if (kind === 'plan') {
    const foe = Math.max(0, ...enemies.map((x) => powerOf(c, x.id).strength));
    const roll = check(rng, me.strength, 10 + foe, lean);
    if (foe) why.push('an enemy stands in the way');
    const by = roll.ok ? (roll.nat === 20 || roll.by >= 5 ? 2 : 1) : roll.nat === 1 && me.plan ? -1 : 0;
    const done = me.plan + by >= size;
    const names = { f, region };
    if (done) {
      // Whoever wants to rule has somewhere to rule now, if anywhere is free.
      const free = ['power', 'order', 'faith', 'war'].includes(me.aim) ? regions.filter((r) => !byId(c.factions, r.heldBy)) : [];
      const land = free.includes(here) ? here : free.length ? rng.pick(free) : null;
      if (land) Object.assign(names, { region: land });
      return made(null, { roll, done, ...(land ? { regionId: land.id } : {}), line: say(land ? `${W.DONE} ${W.HOLDS}` : W.DONE, names), rumour: rumourOf(rng, W.DONE_RUMOUR, names), hook: W.DONE_HOOK,
        effects: [{ k: 'plan', id: f.id, by, done }, { k: 'strength', id: f.id, by: 1 },
          ...(land ? [{ k: 'hold', id: land.id, to: f.id }] : [])], fight: { folk: me.folk, difficulty: 'high' } });
    }
    return made(null, { roll, line: say(rng.pick(W.PLAN[me.aim][roll.ok ? 'up' : 'no']), names),
      rumour: rumourOf(rng, roll.ok ? W.PLAN_RUMOUR : W.PLAN_FAILED_RUMOUR, names),
      hook: roll.ok ? W.PLAN_HOOK[me.aim] : W.PLAN_FAILED_HOOK, effects: [...(by ? [{ k: 'plan', id: f.id, by }] : []),
        // A natural 1 costs people, not only time.
        ...(roll.nat === 1 ? [{ k: 'strength', id: f.id, by: -1 }] : [])],
      fight: roll.ok ? { folk: me.folk, difficulty: 'moderate' } : null });
  }
  if (kind === 'strike') {
    const o = rng.pick(enemies);
    const foe = powerOf(c, o.id);
    const theirs = d20(rng, { helped: 1, crossed: -1 }[deeds.get(o.id)?.what] || 0);
    const roll = { ...d20(rng, lean), bonus: me.strength, against: theirs.nat + foe.strength };
    roll.total = roll.nat + roll.bonus;
    roll.dc = roll.against;
    roll.ok = roll.total > roll.against;
    why.push(feels.get(o.id) < 0 ? 'there is bad blood between them' : 'they want the strongest rival broken');
    const effects = roll.ok ? [{ k: 'strength', id: o.id, by: -1 }, ...(foe.plan ? [{ k: 'plan', id: o.id, by: -1 }] : [])]
      : roll.against - roll.total >= 5 ? [{ k: 'strength', id: f.id, by: -1 }] : [];
    // A blow falls on what they hold, and a hard one, or the last one, takes it.
    const theirsToo = regions.filter((r) => r.heldBy === o.id);
    if (theirsToo.length) region = theirsToo.includes(here) ? here : rng.pick(theirsToo);
    const takes = Boolean(roll.ok && theirsToo.length && (roll.total - roll.against >= 5 || foe.strength <= 1));
    if (takes) effects.push({ k: 'hold', id: region.id, to: f.id });
    if (!(feels.get(o.id) < 0)) effects.push({ k: 'tie', id: f.id, to: o.id, words: 'rival of', feeling: -1 });
    const names = { f, o, region };
    return made(o, { roll, regionId: region?.id || null, line: say(`${rng.pick(W.STRIKE[roll.ok ? 'up' : 'no'])}${takes ? ` ${W.HOLDS}` : ''}`, names), rumour: rumourOf(rng, W.STRIKE_RUMOUR, names),
      hook: W.STRIKE_HOOK, effects, fight: { folk: me.folk, difficulty: 'moderate' } });
  }
  if (kind === 'recruit') {
    const roll = check(rng, 2, 9 + 2 * me.strength, lean);
    if (!me.strength) why.push('they were broken, and begin again');
    const names = { f, region };
    return made(null, { roll, line: say(rng.pick(W.RECRUIT[roll.ok ? 'up' : 'no']), names), rumour: rumourOf(rng, W.RECRUIT_RUMOUR, names),
      hook: W.RECRUIT_HOOK, effects: roll.ok ? [{ k: 'strength', id: f.id, by: 1 }] : [] });
  }
  if (kind === 'squeeze') {
    const roll = check(rng, me.strength, 12, lean);
    const way = down ? 'down' : 'up';
    const names = { f, region };
    return made(null, { roll, line: say(rng.pick(W.SQUEEZE[roll.ok ? way : 'no']), names), rumour: rumourOf(rng, W.SQUEEZE_RUMOUR, names),
      hook: W.SQUEEZE_HOOK, effects: roll.ok ? [{ k: 'price', id: region.id, by: way === 'up' ? 0.1 : -0.1 }] : [] });
  }
  if (kind === 'court') {
    const o = rng.pick(strangers);
    const roll = check(rng, me.strength, 13, lean);
    const names = { f, o, region };
    return made(o, { roll, line: say(rng.pick(W.COURT[roll.ok ? 'up' : 'no']), names), rumour: rumourOf(rng, W.COURT_RUMOUR, names),
      hook: W.COURT_HOOK, effects: roll.ok ? [{ k: 'tie', id: f.id, to: o.id, words: 'friend of', feeling: 1 }] : [] });
  }
  // What concerns the heroes happens where they are.
  region = here;
  const side = standing <= -3 ? 'foe' : standing >= 3 ? 'friend' : 'other';
  if (side !== 'other') why.push(`their standing with the party is ${standing > 0 ? '+' : ''}${standing}`);
  const roll = check(rng, me.strength, 12);
  const names = { f, region };
  return made(null, { roll, line: say(W.PARTY[side][roll.ok ? 'up' : 'no'], names), rumour: rumourOf(rng, W.PARTY_RUMOUR, names),
    hook: W.PARTY_HOOK[side], ...(roll.ok && W.PARTY_LAY[side] ? { lay: W.PARTY_LAY[side] } : {}), effects: side === 'other' && standing > -10 && standing < 10 ? [{ k: 'standing', id: f.id, by: roll.ok ? 1 : -1 }] : [],
    fight: side === 'foe' && roll.ok ? { folk: me.folk, difficulty: roll.nat >= 18 ? 'high' : 'moderate' } : null });
}

function landOf(c, rng) {
  const regions = list(c.regions).filter((r) => r?.id);
  if (!regions.length) return null;
  const region = rng.pick(regions);
  const was = Number(region.priceMod) || 1;
  // No price runs away: one that is far up does not climb by itself.
  const row = rng.pick(W.LAND.filter((x) => !x.price || (x.price > 0 ? was < 1.2 : was > 0.85)));
  const names = { region };
  return { factionId: null, kind: 'land', regionId: region.id, why: [], names, line: say(row.line, names),
    rumour: { text: row.rumour[0], true: row.rumour[1] }, hook: row.hook, ...(row.lay ? { lay: row.lay } : {}),
    effects: row.price ? [{ k: 'price', id: region.id, by: row.price }] : [],
    fight: row.folk ? { folk: row.folk, difficulty: 'moderate' } : null };
}

/** How the factions a quest helped or crossed see the party now. */
function thanksOf(c, deeds, rng) {
  const region = currentRegion(c);
  return [...deeds].flatMap(([id, d]) => {
    const f = list(c.factions).find((x) => x?.id === id);
    const sum = d.quests.reduce((n, q) => n + (q.did === 'helped' ? 1 : -1), 0);
    if (!f || !sum) return [];
    const way = sum > 0 ? 'up' : 'down';
    const names = { f, region };
    return [{ factionId: id, kind: 'deed', regionId: region?.id || null, why: d.quests.map((q) => `"${q.name}" was ${q.failed ? 'not done' : 'done'}`), names,
      line: say(rng.pick(W.DEED[way]), names), rumour: rumourOf(rng, W.DEED_RUMOUR, names), hook: W.DEED_HOOK[way],
      effects: [{ k: 'standing', id, by: Math.max(-3, Math.min(3, sum)) }] }];
  });
}

/** The offers of turn `n`, from the campaign as it stands. Pure. `only`: the factions that may move. */
export function offersFor(c, { n, again = 0, from, to, only = null, deeds = deedsOf(c) }) {
  const chance = seededRng(int(c.moves?.seed, 0, 2 ** 32 - 1, 1)).stream(`turn:${n}:${again}`);
  const order = chance.stream('order');
  const able = list(c.factions).filter((f) => f?.id && powerOf(c, f.id).aim !== 'none' && (!only || only.has(f.id)))
    .map((f) => ({ f, acted: powerOf(c, f.id).acted, luck: order.float() }))
    // Whoever has waited longest goes first.
    .sort((a, b) => a.acted - b.acted || a.luck - b.luck).slice(0, MOST_AT_ONCE);
  return [...able.map(({ f }) => moveOf(c, f, chance.stream(`f:${f.id}`), deeds)), ...thanksOf(c, deeds, chance.stream('deeds')), landOf(c, chance.stream('land'))].filter(Boolean)
    .map(({ names, ...o }, i) => ({ ...o, id: `mv-${n}-${again}-${i}`, state: 'open',
      day: from + chance.stream(`day:${i}`).int(to - from + 1) }))
    .sort((a, b) => a.day - b.day || a.id.localeCompare(b.id));
}

/* ------------------------------------------------------------------ */
/* inside a change of the campaign                                     */
/* ------------------------------------------------------------------ */

/** Begin, with the first turn about the days that come now. */
export function begin(c, seed, quests = []) {
  if (isOn(c)) return;
  c.moves = { seed: seed >>> 0, every: 7, size: 6, last: todayOf(c) - 1, n: 0, again: 0, powers: {}, party: {}, open: [] };
  count(c, quests);        // what was over before this is no news
}

export function setPower(c, id, patch) {
  if (!isOn(c) || !list(c.factions).some((f) => f?.id === id)) return;
  c.moves.powers = { ...c.moves.powers, [id]: { ...powerOf(c, id), ...patch } };
}

export function setParty(c, id, what) {
  if (!isOn(c)) return;
  const { [id]: _, ...rest } = c.moves.party || {};
  c.moves.party = ['helped', 'crossed'].includes(what) ? { ...rest, [id]: what } : rest;
}

/**
 * Work out the next turn. `n` is the turn the screen saw, so that two screens
 * that ask at once make one turn and not two. Answers false when it was not
 * made. What was still open is left.
 */
export function workOut(c, n, quests = []) {
  if (!isOn(c) || (c.moves.n || 0) !== n) return false;
  const { from, to, early } = nextTurn(c);
  if (early) return false;
  const turn = n + 1;
  const deeds = deedsOf(c, quests);
  c.moves.open = offersFor(c, { n: turn, from, to, deeds });
  Object.assign(c.moves, { n: turn, again: 0, last: to, span: { from, to }, deeds: [...deeds] });
  for (const o of c.moves.open) if (o.factionId && o.kind !== 'deed') setPower(c, o.factionId, { acted: turn });
  c.moves.party = {};
  count(c, quests);
  return true;
}

/** The same days once more, with other dice. Only while nothing of it was kept. */
export function rollAgain(c, n, quests = []) {
  if (!isOn(c) || c.moves.n !== n || !c.moves.span || offersOf(c).some((o) => o.state === 'kept')) return false;
  const again = (c.moves.again || 0) + 1;
  // The same ones move, or one of them would have lost its turn.
  const only = new Set(offersOf(c).filter((o) => o.kind !== 'deed').map((o) => o.factionId));
  // What was said or done since counts in this one, and so not in the next.
  const deeds = new Map([...list(c.moves.deeds), ...deedsOf(c, quests)]);
  c.moves.open = offersFor(c, { n, again, only, deeds, ...c.moves.span });
  c.moves.deeds = [...deeds];
  c.moves.party = {};
  count(c, quests);
  c.moves.again = again;
  return true;
}

/** Count the days from today again, after the date was moved by hand. */
export function fromToday(c) {
  if (isOn(c)) c.moves.last = todayOf(c) - 1;
}

const byId = (rows, id) => list(rows).find((x) => x?.id === id);
const cents = (n) => Math.round(n * 100) / 100;

/** Do one effect. Answers it as it was done, or null when it could not be. */
export function doOne(c, e, tieId) {
  if (e.k === 'price') {
    const r = byId(c.regions, e.id);
    if (!r) return null;
    const was = Number(r.priceMod) || 1;
    r.priceMod = cents(Math.max(0.5, Math.min(2, was + e.by)));
    return { ...e, by: cents(r.priceMod - was), value: r.priceMod };
  }
  if (e.k === 'hold') {
    const r = byId(c.regions, e.id);
    if (!r || !byId(c.factions, e.to) || r.heldBy === e.to) return null;
    const did = { ...e, ...(has(r, 'heldBy') ? { was: r.heldBy } : {}) };
    r.heldBy = e.to;
    return did;
  }
  const f = byId(c.factions, e.id);
  if (!f) return null;
  if (e.k === 'standing') {
    const was = Number(f.standing) || 0;
    f.standing = held(was + e.by);
    // The world's own doing is not the party's.
    if (Number.isFinite(c.moves.stood?.[f.id])) c.moves.stood[f.id] += f.standing - was;
    return { ...e, by: f.standing - was, value: f.standing };
  }
  if (e.k === 'tie') {
    if (!byId(c.factions, e.to) || list(f.ties).some((t) => t?.id === tieId)) return null;
    f.ties = [...list(f.ties), { id: tieId, to: { kind: 'factions', id: e.to }, words: e.words, way: 'both', feeling: e.feeling, shown: false, ...(e.past ? { past: true } : {}) }];
    return { ...e, tieId };
  }
  const p = powerOf(c, e.id);
  const now = e.k === 'strength' ? Math.max(0, Math.min(5, p.strength + e.by))
    : e.done ? 0 : Math.max(0, Math.min(sizeOf(c) - 1, p.plan + e.by));
  setPower(c, e.id, { [e.k]: now });
  return { ...e, by: now - p[e.k], value: now };
}

/** Its numbers happen. Answers what was done, or null when it was answered already. */
export function keepIn(c, id) {
  const o = offersOf(c).find((x) => x.id === id);
  if (!o || o.state === 'kept') return null;
  const did = o.effects.map((e, i) => doOne(c, e, `tie-${longHash(`${c.id}\n${o.id}\n${c.moves.seed}\n${i}`)}`)).filter(Boolean);
  Object.assign(o, { state: 'kept', did });
  const { day, factionId, regionId, line, hook, rumour, lay } = o;
  c.moves.news = [{ id: o.id, day, factionId, regionId, line, hook, rumour, ...(lay ? { lay } : {}) }, ...newsOf(c).filter((x) => x.id !== o.id)]
    .sort((a, b) => b.day - a.day).slice(0, NEWS_MOST);
  return did;
}

/** Take one effect back, as it was done. Answers the number that moved, or null. */
export function undoOne(c, e) {
  if (e.k === 'hold') {
    const r = byId(c.regions, e.id);
    // Whoever took it since keeps it.
    if (r?.heldBy !== e.to) return null;
    if (has(e, 'was')) r.heldBy = e.was; else delete r.heldBy;
    return null;
  }
  if (e.k !== 'tie') return doOne(c, { k: e.k, id: e.id, by: -e.by });
  const f = byId(c.factions, e.id);
  if (f) f.ties = list(f.ties).filter((t) => t?.id !== e.tieId);
  // One that had none is as it was.
  if (f && !f.ties.length) delete f.ties;
  return null;
}

/** Take the numbers back, by as much as they moved. Answers what was undone. */
export function undoIn(c, id) {
  const o = offersOf(c).find((x) => x.id === id);
  if (!o || o.state !== 'kept') return null;
  const back = list(o.did).map((e) => undoOne(c, e)).filter(Boolean);
  o.state = 'open';
  delete o.did;
  c.moves.news = newsOf(c).filter((x) => x.id !== id);
  return back;
}

export function leaveIn(c, id) {
  const o = offersOf(c).find((x) => x.id === id);
  if (o && o.state !== 'kept') o.state = o.state === 'left' ? 'open' : 'left';
}

/* ------------------------------------------------------------------ */
/* saved                                                               */
/* ------------------------------------------------------------------ */

const pageId = (c, o, what) => `pg-${longHash([c.id, c.moves.seed, o.id, what].join('\n'))}`;

/** The event of the timeline that an offer becomes: hidden, and the agenda in a part for the DM. */
export function eventOf(c, o) {
  const agenda = o.done ? String(byId(c.factions, o.factionId)?.agenda || '').trim() : '';
  return { ...newPage({ campaignId: c.id, kind: 'event', name: '', day: o.day }), id: pageId(c, o, 'event'),
    parts: [{ ...newPart(o.line, 'party'), id: `pt-${longHash(o.line)}` }, ...(agenda ? [{ ...newPart(agenda, 'dm'), id: `pt-${longHash(agenda)}` }] : [])] };
}

/**
 * Keep one. The page first, under an id that is always the same: whoever stops
 * half way asks again and writes it once. Resolves { saved, did, page }; `did`
 * is null when another screen has kept it.
 */
export async function keepMove(campaign, offer) {
  const { record: page } = await db.add('pages', eventOf(campaign, offer));
  let did = null;
  const saved = await changeCampaign(campaign, (c) => { did = keepIn(c, offer.id); });
  return { saved, did, page };
}

/** Take one back. The event goes too, unless somebody has changed it or shown it: then `stays`. */
export async function undoMove(campaign, offer) {
  let back = null;
  const saved = await changeCampaign(campaign, (c) => { back = undoIn(c, offer.id); });
  if (!back) return { saved, back, stays: false };
  const wrote = eventOf(campaign, offer);
  const page = await db.get('pages', wrote.id);
  if (!page) return { saved, back, stays: false };
  const words = (p) => JSON.stringify([p.name, p.day, partsOf(p).map((x) => [x.text, x.who])]);
  const asWas = words(page) === words(wrote) && !isShownPage(page) && !page.picture;
  if (asWas) await removePage(page.id);
  return { saved, back, stays: !asWas, page: asWas ? null : page };
}

/** Whom the quest of an offer is for or against, where the hook leaves no doubt. */
function sidesOf(c, o) {
  if (['plan', 'squeeze'].includes(o.kind)) return { crossesId: o.factionId };
  const standing = Number(byId(c.factions, o.factionId)?.standing) || 0;
  return o.kind === 'party' && standing >= 3 ? { helpsId: o.factionId } : {};
}

/** Write its hook down as a quest: a rumour, hidden, all of it for the DM. Once. */
export async function questFrom(campaign, offer, name) {
  const { record } = await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'quest', name, ...questStart(), state: 'rumour',
    ...(offer.regionId ? { regionId: offer.regionId } : {}), ...sidesOf(campaign, offer) }), id: pageId(campaign, offer, 'quest'),
  parts: [newPart(`${offer.line}\n\n${offer.hook}`), newPart(`What people say (${offer.rumour.true ? 'true' : 'not true'}): ${offer.rumour.text}`)] });
  const saved = await changeCampaign(campaign, (c) => { const o = byId(offersOf(c), offer.id); if (o) o.questId = record.id; });
  return { saved, page: record };
}

/* ------------------------------------------------------------------ */
/* who comes to fight                                                  */
/* ------------------------------------------------------------------ */

/**
 * A fight of one creature type that fits the party: a leader and those who
 * follow, inside the 2024 XP budget, nobody above the party's level and no
 * more than two for each hero. { monsters: [{ id, name, count }], xp, budget,
 * difficulty }, or null when the bestiary has nobody small enough.
 */
export function muster(monsters, { folk, levels, difficulty = 'moderate', seed = 1 }) {
  const party = levels.length ? levels : [3, 3, 3, 3];
  const budget = encounterBudget(party, difficulty);
  const most = Math.max(1, Math.round(party.reduce((a, b) => a + b, 0) / party.length));
  const xpOf = (m) => CR_XP[m.cr] || 0;
  const able = monsters.filter((m) => m.type === folk && Number(m.cr) <= most && xpOf(m) > 0 && xpOf(m) <= budget)
    .sort((a, b) => xpOf(a) - xpOf(b) || a.id.localeCompare(b.id));
  if (!able.length) return null;
  const rng = seededRng(seed).stream('muster');
  const share = able.filter((m) => xpOf(m) >= budget * 0.25 && xpOf(m) <= budget * 0.7);
  const leader = rng.pick(share.length ? share : able.slice(-3));
  const picked = new Map([[leader, 1]]);
  let left = budget - xpOf(leader);
  let heads = Math.max(2, party.length * 2) - 1;
  while (heads > 0) {
    const next = able.filter((m) => xpOf(m) <= left && xpOf(m) <= xpOf(leader));
    if (!next.length) break;
    // The strongest that still fit, so few strong ones rather than a crowd.
    const m = rng.pick(next.slice(-4));
    const count = Math.max(1, Math.min(heads, Math.floor(left / xpOf(m)), 1 + rng.int(4)));
    picked.set(m, (picked.get(m) || 0) + count);
    left -= xpOf(m) * count;
    heads -= count;
  }
  const xp = budget - left;
  return { monsters: [...picked].map(([m, count]) => ({ id: m.id, name: m.name, count })), xp, budget,
    difficulty: fightDifficulty(xp, party) };
}

/** Put it among the prepared fights of the Stage, once. Resolves the campaign as saved. */
export const prepareFight = (campaign, offer, name, fight) => changeCampaign(campaign, (c) => {
  const id = `tpl-${longHash(`${c.moves?.seed}\n${offer.id}`)}`;
  const o = byId(offersOf(c), offer.id);
  if (o) o.fightId = id;
  if (byId(c.encounterTemplates, id)) return;
  c.encounterTemplates = [...list(c.encounterTemplates), { id, name: name.slice(0, 60), monsters: fight.monsters.map((m) => ({ monsterId: m.id, count: m.count })) }];
});
