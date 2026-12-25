/**
 * Talks played by seed, to see what the rules of a talk come to.
 *
 * IT HOLDS NO RULE. Every turn is `resolve()` of the core/social.js that
 * ships; here is only who plays and how they choose. The parties and their
 * ways of playing are those of docs/foundry/research/3.12-band.md, which was
 * written before any of this and is never edited: when the numbers leave the
 * band, the engine is at fault and not the band.
 *
 * Scene `i` of a case has the seed `<seed>:<i>`, so any one can be played
 * again by itself, with every turn kept.
 */

import { seededRng } from '../core/rng.js';
import { openScene, playTurn, resolve } from '../core/social.js';

/** One number for the five ways that ask for something, and one for the Probe. */
export const PARTIES = {
  'strong-1': { party: 'strong', level: 1, ask: 5, probe: 3, name: 'A good talker, level 1' },
  'strong-5': { party: 'strong', level: 5, ask: 7, probe: 4, name: 'A good talker, level 5' },
  'none-1': { party: 'none', level: 1, ask: 2, probe: 3, name: 'No talker, level 1' },
  'none-5': { party: 'none', level: 5, ask: 3, probe: 4, name: 'No talker, level 5' },
};

export const POLICIES = {
  plain: { name: 'Plain', does: 'Never probes. Stays with what works, and leaves what failed.' },
  probe: { name: 'Probe first', does: 'Finds out what moves them, then asks.' },
  random: { name: 'Random', does: 'Any way and any manner, and remembers nothing.' },
  press: { name: 'Always press', does: 'As plain, pressing on every turn.' },
};

/** What can be taken out, by the names `resolve()` knows. */
export const EXTRAS = ['approaches', 'stances', 'margins', 'probe', 'tokens', 'suspicion', 'objections', 'attitude'];

/** Wins in 100 as they were worked out, not played: docs/foundry/research/3.12-numbers.md. The same as in sim/social-bars.json. */
export const EXACT = {
  'strong-1': { plain: 45.6, token: 66.6, probe: 52.9, random: 29.6, press: 29.3 },
  'strong-5': { plain: 59.7, token: 79.0, probe: 68.6, random: 41.5, press: 39.2 },
  'none-1': { plain: 26.3, token: 45.4, probe: 36.1, random: 15.1, press: 17.5 },
  'none-5': { plain: 32.5, token: 52.7, probe: 44.3, random: 19.9, press: 21.0 },
};
export const exactOf = (party, policy, token) => EXACT[party]?.[token ? (policy === 'plain' ? 'token' : '') : policy] ?? null;

/** The twenty lines of the band's table. */
export const CASES = Object.keys(PARTIES).flatMap((party) => [
  { party, policy: 'plain', token: false }, { party, policy: 'plain', token: true },
  { party, policy: 'probe', token: false }, { party, policy: 'random', token: false }, { party, policy: 'press', token: false }]);

/** A win is an Interest of 4 or 5, and in every case the party stops there. */
export const WON = 4;
const NOBODY = 'npc-sim';

/** The person they face: neither for nor against, one thing that moves them and one that puts them off. */
function facing({ archetype, seed, rules }, rng) {
  const asking = Object.keys(rules.approaches).filter((id) => id !== 'probe');
  const [moves, stops] = rng.shuffle(asking);
  const social = archetype ? { archetype, int: 10 } : { archetype: 'keeper', int: 10,
    motivations: [{ id: 'a1', text: 'What moves them', approach: moves, found: false }],
    pitfalls: [{ id: 'b1', text: 'What puts them off', approach: stops, found: false }] };
  const ready = { id: `scn-${seed}`, state: 'ready', cast: [NOBODY], speaker: NOBODY, interest: 2, patience: 3,
    flat: false, simple: false, showInterest: false, helped: false, objections: [], facts: [], claims: [], turns: [] };
  return openScene(ready, { [NOBODY]: { id: NOBODY, name: 'Somebody', disposition: 0, social } }, rules).scene;
}

/**
 * What a party does next. `last` is the turn before, `{ approach, won }`, or null when
 * there is nothing to go by; `token` is whether they hold one still, and then it is played.
 */
function choose({ policy, token, off, rules }, scene, last, rng) {
  const asking = Object.keys(rules.approaches).filter((id) => id !== 'probe');
  const move = { id: null, heroId: 'hero-sim', approach: null, stance: 'sincere', find: null, token: null, help: false, claim: null, lean: null, attitude: null };
  if (policy === 'random') {
    const allowed = (more) => resolve(scene, { ...move, ...more }, { total: 0 }, { rules, off }).refused === null;
    const finds = ['motivation', 'pitfall', 'objection'].filter((find) => allowed({ approach: 'probe', find }));
    const approach = rng.pick(finds.length ? [...asking, 'probe'] : asking);
    return { ...move, approach, stance: rng.pick(Object.keys(rules.stances)), find: approach === 'probe' ? rng.pick(finds) : null };
  }
  const who = scene.people[scene.speaker];
  const known = who.motivations.find((m) => m.found);
  const met = who.pitfalls.filter((p) => p.found).map((p) => p.approach);
  // Finding out is worth a turn only where there is a Probe, and where what it finds counts.
  if (policy === 'probe' && !known && scene.patience >= 2 && !off.includes('probe') && !off.includes('approaches')) {
    return { ...move, approach: 'probe', stance: 'guarded', find: 'motivation' };
  }
  const stance = policy === 'press' ? 'pressing' : 'sincere';
  if (known) return { ...move, stance, approach: known.approach };
  if (last?.won && !met.includes(last.approach)) return { ...move, stance, approach: last.approach };
  const open = asking.filter((id) => !met.includes(id) && !(last && !last.won && last.approach === id));
  return { ...move, stance, approach: rng.pick(open),
    token: token ? { id: 'tok-sim', kind: 'evidence', text: 'What they asked for', tags: [...scene.objections[0].tags], answers: null } : null };
}

/**
 * One talk, from the first word to the last.
 *
 * @param {{ party, policy: string, token?: boolean, archetype?: string, off?: string[], seed: string, keep?: boolean, rules: Object }} how
 *   `party` is one of PARTIES by its name, or `{ ask, probe }`. With no `archetype` the person is the band's own
 * @returns {{ end: number, rolls: number, start?, turns? }} `turns` only with `keep`: `{ move, dice, out, after }`
 */
export function playScene({ party, policy = 'plain', token = false, archetype = null, off = [], seed, keep = false, rules }) {
  const skills = typeof party === 'string' ? PARTIES[party] : party;
  const rng = seededRng(String(seed));
  const [faces, mind] = [rng.stream('dice'), rng.stream('party')];
  const start = facing({ archetype, seed, rules }, rng.stream('person'));
  const turns = [];
  let scene = start;
  let last = null;
  let rolls = 0;
  let playedToken = false;
  while (scene.interest < WON && scene.patience > 0) {
    const move = choose({ policy, token: token && !playedToken, off, rules }, scene, last, mind);
    const dice = { dice: [faces.die(20), faces.die(20)], skill: move.approach === 'probe' ? skills.probe : skills.ask, total: null, added: 0 };
    // Kept, a turn is the whole of one, with the answer and the line of the talk. What it comes to is the same.
    const { scene: after, ...out } = keep && !off.length ? playTurn(scene, move, dice, rules) : resolve(scene, move, dice, { rules, off });
    if (out.refused) throw new Error(`the party was refused: ${out.refused}`);
    if (keep) turns.push({ move, dice, out, after });
    playedToken = playedToken || !!move.token;
    if (out.result === 'token') {
      last = null;
    } else {
      rolls += 1;
      last = move.approach === 'probe' ? null : { approach: move.approach, won: out.result === 'won' || out.result === 'won5' };
    }
    scene = after;
  }
  return { end: scene.interest, rolls, ...(keep ? { start, turns } : {}) };
}

/**
 * Many talks of one case, `from` the one with that number on.
 *
 * @returns {{ n: number, ends: string, wins: number, rolls: number }} `ends` has the last Interest of each, a digit for a talk
 */
export function runCase({ n, from = 0, seed, ...how }) {
  let ends = '';
  let wins = 0;
  let rolls = 0;
  for (let i = from; i < from + n; i += 1) {
    const talk = playScene({ ...how, seed: `${seed}:${i}` });
    ends += talk.end;
    rolls += talk.rolls;
    if (talk.end >= WON) wins += 1;
  }
  return { n, ends, wins, rolls };
}

/** The part of wins in 100, and the range it lies in 95 times out of 100 (Wilson). */
export function share(wins, n) {
  if (!n) return { pct: 0, low: 0, high: 0 };
  const z = 1.96;
  const p = wins / n;
  const mid = (p + (z * z) / (2 * n)) / (1 + (z * z) / n);
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / (1 + (z * z) / n);
  return { pct: 100 * p, low: 100 * Math.max(0, mid - half), high: 100 * Math.min(1, mid + half) };
}
