/**
 * What the stage does to a fight: the same fights played twice, once as they
 * are without places, and once with the feet counting (core/arena.js).
 *
 *   measure({ monsters, campaign, book, seeds })   the fights of the written test campaign
 *   built({ monsters, book, level, most, seeds })  fights built at high difficulty
 *
 * It is no part of the balancer, and no score of a class is made with it. The
 * heroes are four plain ones with the numbers of the campaign's table of allies:
 * two in front, one with a bow and one with spells in back. Foes are read as the
 * written campaign reads them. Without places everybody reaches everybody, which
 * is what the app assumes when the stage is off.
 *
 * Not in it: conditions, legendary actions, reactions but the strike in passing,
 * and people who play cleverly.
 */

import { d20 } from '../core/dice.js';
import { hashString, seededRng } from '../core/rng.js';
import { readActions } from '../core/fight.js';
import { buildEncounter } from './encounter.js';
import { readFoe, throwDice, through } from './foes.js';
import * as arena from '../core/arena.js';

const MAX_ROUNDS = 25;
const WALK = 30;
/**
 * Guesses, SET and not measured: how often a melee foe that nobody holds goes for the
 * back line, what a fighter's thrown weapon does of a swing's damage (0: they have
 * none, and only run), and by what part those in front have more hit points than those in back.
 */
export const GUESSES = { past: 0.25, thrown: 0.7, sturdy: 0.15 };

const kept = new WeakMap();
function foeKit(m, book) {
  if (kept.has(m)) return kept.get(m);
  const kit = readFoe(m, book, true);
  const acts = new Map(readActions(m).map((a) => [a.name, a]));
  const wordsOf = (name) => acts.get(name)?.text || (m.actions || []).find((a) => a.name === name)?.text || '';
  const speeds = arena.speedsOf(m.speed);
  const swings = kit.swings.map((a) => ({ ...a, ...arena.reachOf(wordsOf(a.name)) }));
  const bigs = kit.bigs.map((b) => {
    const t = wordsOf(b.name);
    const spell = book.spells.find((s) => s.name === b.name);
    const area = arena.areaIn(t || spell?.text, spell ? arena.spellFeet(spell.range) : null);
    return { ...b, shape: area?.shape || '', ft: area?.ft || 0, range: area ? area.range : Number(/within (\d+) feet/i.exec(t)?.[1]) || (spell && arena.spellFeet(spell.range)) || 30 };
  });
  const out = { ...kit, swings, bigs, speed: Math.max(speeds.walk || 0, speeds.fly || 0, speeds.walk === undefined && speeds.fly === undefined ? WALK : 0), size: m.size };
  kept.set(m, out);
  return out;
}

/** The four, by the row of the table for their level. */
function party(row, sturdy = GUESSES.sturdy) {
  const [front, back] = [1 + sturdy, 1 - sturdy].map((k) => ({ hp: Math.round(row.hp * k), max: Math.round(row.hp * k) }));
  const base = { side: 'ally', ac: row.ac, hp: row.hp, max: row.hp, save: row.save, speed: WALK, bursts: 0, heals: 0 };
  return [
    { ...base, ...front, id: 'fighter', home: 'front', kind: 'melee' }, { ...base, ...front, id: 'cleric', home: 'front', kind: 'melee', heals: row.heals },
    { ...base, ...back, id: 'archer', home: 'back', kind: 'bow' }, { ...base, ...back, id: 'mage', home: 'back', kind: 'spell', bursts: row.bursts }];
}

/** One fight to its end. `on`: with places. Answers what came of it, and leaves the heroes as they are after it. */
export function play({ heroes, step, row, byId, book, seed, on, gap = arena.GAP, count, guess = GUESSES }) {
  const stream = (...who) => seededRng(hashString(`${seed}:${who.join(':')}`));
  const bring = (list, tag) => list.flatMap(([id, n]) => {
    const m = byId.get(id);
    if (!m) return [];
    const kit = foeKit(m, book);
    return Array.from({ length: n }, (_, i) => ({ id: `${tag}${id}${i}`, side: 'enemy', kit, hp: kit.hp, max: kit.hp, ac: kit.ac, speed: kit.speed, size: kit.size,
      home: kit.swings.length && kit.swings.every((a) => !a.reach) ? 'back' : 'front', used: {}, waits: {} }));
  });
  let rows = [...heroes, ...bring(step.foes, 'a')].map((c) => ({ ...c, at: undefined, on: [], walked: 0 }));
  const lay = () => { rows = arena.layOut(rows, { gap, homes: Object.fromEntries(rows.map((c) => [c.id, c.home])) }); };
  if (on) lay();
  const get = (id) => rows.find((c) => c.id === id);
  const up = (side) => rows.filter((c) => c.side === side && c.hp > 0);
  const set = (id, more) => { rows = rows.map((c) => (c.id === id ? { ...c, ...more } : c)); };
  const score = { foesDid: 0, back: 0, strikes: 0, dashes: 0, lost: 0, rounds: 0, friendly: 0 };

  const harm = (id, n, type, by) => {
    const c = get(id);
    const real = Math.min(c.hp, Math.floor(n * (c.kit ? through(c.kit, type) : 1)));
    set(id, { hp: c.hp - real });
    if (c.side === 'ally' && by === 'enemy') { score.foesDid += real; if (c.home === 'back') score.back += real; }
    if (on && c.hp - real <= 0) rows = arena.tidy(rows);
  };
  const cover = (a, b) => (on && arena.halfCover(rows, a, b) ? 2 : 0);
  /** One roll to hit. `way`: 'disadvantage' or ''. */
  const swing = (me, to, atk, way, rng, plus = 0) => {
    const r = d20({ mod: atk.bonus, disadvantage: way === 'disadvantage', rng });
    if (!(r.isCrit || (!r.isFumble && r.total >= to.ac + plus))) return;
    for (const p of atk.parts) harm(to.id, p.dice ? throwDice(p.dice, rng, r.isCrit) : p.flat * (r.isCrit ? 1.6 : 1), p.type, me.side);
  };
  const SWORD = { bonus: row.hit, parts: [{ flat: row.damage, type: 'force' }] };
  const THROWN = { bonus: row.hit, parts: [{ flat: row.damage * guess.thrown, type: 'force' }] };
  const strikeOf = (c) => (c.kit ? c.kit.swings.find((a) => a.reach) : c.kind === 'melee' ? SWORD : null);
  /** They went from `was`: whoever may strikes them for it. */
  const passing = (was, id) => {
    for (const who of arena.strikesAt(was, rows, id, (c) => strikeOf(c)?.reach || 5)) {
      const c = get(who);
      const atk = strikeOf(c);
      if (!atk || c.reacted || get(id).hp <= 0) continue;
      set(who, { reacted: true });
      score.strikes += 1;
      swing(c, get(id), atk, '', stream('pass', round, who, id));
    }
  };
  /** Walk up and strike. False: they could not get there and dashed. */
  const closeIn = (id, toId, reach) => {
    const me = get(id);
    const was = rows;
    const res = arena.melee(rows, id, toId, me.speed - me.walked, reach);
    if (res.ok) { rows = res.rows; if (res.walked) { set(id, { walked: me.walked + res.walked }); passing(was, id); } return get(id).hp > 0; }
    rows = arena.walk(me.on.length ? arena.leave(rows, id) : rows, id, toId, Math.max(0, me.speed * 2 - me.walked));
    score.dashes += 1;
    passing(was, id);
    return false;
  };
  /** Step up and shoot. Null: out of range. */
  const aim = (id, toId, range, long) => {
    const me = get(id);
    const held = me.on.some((x) => get(x)?.hp > 0);
    const res = arena.shot(me, get(toId), me.speed - me.walked, range, long);
    if (res.how === 'no') return null;
    if (res.walked) { rows = arena.walk(rows, id, toId, res.walked); set(id, { walked: me.walked + res.walked }); }
    return held || res.how === 'disadvantage' ? 'disadvantage' : '';
  };
  const weakest = (list) => list.reduce((a, b) => (b.hp < a.hp ? b : a));
  const nearest = (me, list) => list.reduce((a, b) => (arena.feet(me, b) < arena.feet(me, a) ? b : a));
  const pick = (list, rng) => list[Math.floor(rng.float() * list.length)];
  /** A blast on everybody in `ids`, each with a save of their own. */
  const blast = (ids, { parts, dc, save, half }, spot, by, rng) => {
    const n = parts.map((p) => ({ ...p, n: p.dice ? throwDice(p.dice, rng) : p.flat }));
    const from = spot === null ? null : { at: spot };
    for (const id of ids) {
      const c = get(id);
      if (!c || c.hp <= 0) continue;
      const mod = (c.kit ? c.kit.saves[save] || 0 : c.save) + (save === 'dex' && from ? cover(from, c) : 0);
      const made = d20({ mod, rng }).total >= dc;
      if (by === c.side) score.friendly += 1;
      for (const p of n) harm(id, made ? (half ? p.n / 2 : 0) : p.n, p.type, by);
    }
  };

  let round = 0;
  const heroTurn = (id) => {
    const rng = stream('hero', round, id);
    let me = get(id);
    if (me.heals > 0) {
      const hurt = up('ally').concat(rows.filter((c) => c.side === 'ally' && c.hp <= 0)).filter((c) => c.hp <= c.max * 0.35 && (!on || arena.feet(me, c) <= 60));
      if (hurt.length) { const w = weakest(hurt); set(w.id, { hp: Math.min(w.max, w.hp + row.heal) }); set(id, { heals: me.heals - 1 }); }
    }
    me = get(id);
    if (me.bursts > 0) {
      const big = { parts: [{ flat: row.burst, type: 'fire' }], dc: row.dc, save: 'dex', half: true };
      const all = up('enemy');
      const best = on ? arena.bestSpot(rows, me, { shape: 'sphere', ft: 20, range: 150 }) : { spot: null, foes: all.slice(0, 4).map((c) => c.id), friends: [] };
      if (best && best.foes.length >= 3 && !best.friends.length) { set(id, { bursts: me.bursts - 1 }); blast(best.foes, big, best.spot, 'ally', rng); return; }
    }
    // One with a bow slips away first: the rogue of the book may, for a Bonus Action. The mage stands and casts.
    if (on && me.kind === 'bow' && me.on.length) { rows = arena.leave(rows, id); const off = Math.min(30, get(id).at); set(id, { at: get(id).at - off, walked: off }); }
    for (let i = 0; i < row.swings; i += 1) {
      const foes = up('enemy');
      if (!foes.length || get(id).hp <= 0) return;
      me = get(id);
      if (!on) { swing(me, weakest(foes), SWORD, '', rng); continue; }
      if (me.kind === 'melee') {
        const held = foes.filter((f) => me.on.includes(f.id));
        const to = held.length ? weakest(held) : nearest(me, foes);
        if (arena.toWalk(me, to, 5) > me.speed - me.walked) {
          // Too far to walk: a javelin, once, and the way is for the next turn.
          const way = guess.thrown ? aim(id, to.id, 30, 120) : null;
          if (way === null) { closeIn(id, to.id, 5); score.lost += 1; return; }
          swing(get(id), get(to.id), THROWN, way, rng, cover(get(id), get(to.id)));
          continue;
        }
        if (!closeIn(id, to.id, 5)) return;
        swing(get(id), get(to.id), SWORD, '', rng);
      } else {
        const to = weakest(foes);
        const way = aim(id, to.id, me.kind === 'bow' ? 80 : 120, me.kind === 'bow' ? 320 : 0);
        if (way === null) { rows = arena.walk(rows, id, to.id, Math.max(0, me.speed - me.walked)); score.lost += 1; return; }
        swing(get(id), get(to.id), SWORD, way, rng, cover(get(id), get(to.id)));
      }
    }
  };

  const foeTurn = (id) => {
    const rng = stream('foe', round, id);
    let me = get(id);
    const { kit } = me;
    for (const b of kit.bigs) {
      if (me.waits[b.name]) { if (b.back && 1 + Math.floor(rng.float() * 6) >= b.back) me.waits[b.name] = false; else continue; }
      if ((me.used[b.name] || 0) >= b.uses || !b.parts.length) continue;
      const all = up('ally');
      let ids; let spot = null;
      if (!on) ids = all.slice().sort(() => rng.float() - 0.5).slice(0, b.area).map((c) => c.id);
      else if (b.shape) {
        const best = arena.bestSpot(rows, me, { shape: b.shape, ft: b.ft, range: b.range });
        if (!best || best.friends.length >= best.foes.length) continue;
        ids = [...best.foes, ...best.friends]; spot = b.range ? best.spot : me.at;
      } else {
        const near = all.filter((c) => arena.feet(me, c) <= b.range);
        if (!near.length) continue;
        ids = [pick(near, rng).id];
      }
      me.used[b.name] = (me.used[b.name] || 0) + 1;
      if (b.back) me.waits[b.name] = true;
      blast(ids, b, spot, 'enemy', rng);
      return;
    }
    const aimedAt = pick(up('ally'), rng);
    const past = rng.float() < guess.past;
    for (const atk of kit.swings) {
      const heroes_ = up('ally');
      me = get(id);
      if (!heroes_.length || me.hp <= 0) return;
      if (!on) { swing(me, heroes_.find((c) => c.id === aimedAt.id) || pick(heroes_, rng), atk, '', rng); continue; }
      const held = heroes_.filter((c) => me.on.includes(c.id));
      if (atk.reach && (held.length || !atk.range)) {
        const backs = heroes_.filter((c) => c.home === 'back');
        const to = held.length ? pick(held, rng) : past && backs.length ? nearest(me, backs) : nearest(me, heroes_);
        const was = rows;
        if (arena.toWalk(me, to, atk.reach) > me.speed - me.walked && !held.length) {
          // One that has a bow as well shoots.
          const bow = kit.swings.find((a) => a.range);
          const way = bow ? aim(id, to.id, bow.range, bow.long) : null;
          if (way === null) { closeIn(id, to.id, atk.reach); score.lost += 1; return; }
          swing(get(id), get(to.id), bow, way, rng, cover(get(id), get(to.id)));
          continue;
        }
        if (!closeIn(id, to.id, atk.reach)) return;
        if (was === rows || get(to.id).hp > 0) swing(get(id), get(to.id), atk, '', rng);
      } else if (atk.range) {
        const to = heroes_.find((c) => c.id === aimedAt.id) || pick(heroes_, rng);
        const way = aim(id, to.id, atk.range, atk.long);
        if (way === null) { rows = arena.walk(rows, id, to.id, Math.max(0, me.speed - me.walked)); score.lost += 1; return; }
        swing(get(id), get(to.id), atk, way, rng, cover(get(id), get(to.id)));
      }
    }
  };

  const first = stream('first');
  const begins = (mod) => d20({ mod, rng: first }).total;
  let order = rows.map((c) => [c.id, begins(c.kit ? c.kit.first : 2)]).sort((a, b) => b[1] - a[1]).map(([id]) => id);
  while (round < MAX_ROUNDS && up('ally').length && (up('enemy').length || (step.wave && round < step.wave.round))) {
    round += 1;
    if (step.wave && round === step.wave.round) {
      const more = bring(step.wave.foes, 'b').map((c) => ({ ...c, at: undefined, on: [], walked: 0 }));
      rows = [...rows, ...more];
      order = [...order, ...more.map((c) => c.id)];
      if (on) lay();
    }
    for (const id of order) {
      if (!up('ally').length || !up('enemy').length) break;
      if (get(id).hp <= 0) continue;
      set(id, { walked: 0, reacted: false });
      if (get(id).side === 'ally') heroTurn(id); else foeTurn(id);
    }
  }
  score.rounds = round;
  if (count) for (const [k, v] of Object.entries(score)) count[k] = (count[k] || 0) + v;
  return { won: !up('enemy').length && up('ally').length > 0, heroes: heroes.map((h) => { const c = get(h.id); return { ...h, hp: c.hp, heals: c.heals, bursts: c.bursts }; }) };
}

const rowOf = (campaign, level) => {
  const [, ac, hp, save, hit, swings, damage, burst, bursts, dc, heal, heals] = campaign.allies.rows.find((r) => r[0] === level);
  return { ac, hp, save, hit, swings, damage, burst, bursts, dc, heal, heals };
};
const shares = (n) => Math.round(n * 1000) / 10;

/** The written campaign, `seeds` times each way: a day goes on with the hit points and spells that are left, and ends when a fight is lost. */
export function measure({ monsters, campaign, book, seeds = 40, levels = null, gap = arena.GAP, guess = GUESSES }) {
  const byId = new Map([...monsters, ...(campaign.monsters || [])].map((m) => [m.id, m]));
  const out = [];
  for (const { level, days } of campaign.levels) {
    if (levels && !levels.includes(level)) continue;
    const row = rowOf(campaign, level);
    const res = { level };
    for (const on of [false, true]) {
      const count = {};
      let [fights, won, whole, left] = [0, 0, 0, 0];
      for (let s = 0; s < seeds; s += 1) {
        days.forEach((day, d) => {
          let heroes = party(row, guess.sturdy);
          let share = 0.9;
          let stands = true;
          day.steps.forEach((step, n) => {
            if (step.rest) { const more = Math.min(0.45, share); share -= more; heroes = heroes.map((h) => ({ ...h, hp: Math.min(h.max, h.hp + Math.round(h.max * more)) })); }
            if (!step.foes) return;
            // A fight that is not come to counts as lost: else a hard day would hide its own end.
            fights += 1;
            if (!stands) return;
            const got = play({ heroes, step, row, byId, book, seed: `${s}:${level}.${d}.${n}`, on, gap, count, guess });
            heroes = got.heroes.map((h) => ({ ...h, hp: Math.max(h.hp, got.won ? 1 : 0) }));
            if (got.won) won += 1; else stands = false;
          });
          whole += stands ? 1 : 0;
          left += heroes.reduce((n, h) => n + h.hp, 0) / heroes.reduce((n, h) => n + h.max, 0);
        });
      }
      const played = seeds * days.length;
      res[on ? 'on' : 'off'] = { won: shares(won / fights), days: shares(whole / played), left: shares(left / played), count };
    }
    out.push(res);
  }
  return out;
}

/** Fights built as the app builds them, at high difficulty, each from full strength: wins in 100 each way. */
export function built({ monsters, campaign, book, level, most, seeds = 400, gap = arena.GAP, slow = null, guess = GUESSES }) {
  const row = rowOf(campaign, level);
  const byId = new Map(monsters.map((m) => [m.id, slow === null ? m : { ...m, speed: `${slow} ft.` }]));
  const wins = { off: 0, on: 0 };
  const counts = { off: {}, on: {} };
  for (let s = 0; s < seeds; s += 1) {
    const made = buildEncounter(monsters, [level, level, level, level], seededRng(hashString(`built:${level}:${most}:${s}`)), { maxMonsters: most, difficulty: 'high' });
    const many = new Map();
    for (const m of made.monsters) many.set(m.stat.id, (many.get(m.stat.id) || 0) + 1);
    const step = { foes: [...many] };
    for (const on of [false, true]) {
      if (play({ heroes: party(row, guess.sturdy), step, row, byId, book, seed: `b${s}`, on, gap, count: counts[on ? 'on' : 'off'], guess }).won) wins[on ? 'on' : 'off'] += 1;
    }
  }
  return { level, most, off: shares(wins.off / seeds), on: shares(wins.on / seeds), counts };
}
