/**
 * A fight of the DM's, tried out before the evening: the foes of a scene, played
 * in the test campaign by heroes of the classes at this table.
 *
 * It is a trial and no promise. Who fights is a standard hero of each class at the
 * party's level, with the three friends the written campaign has, so a party of
 * four. It knows nothing of the real sheets, of the ground, or of what the
 * table thinks of. What is said of it says so.
 */

import { playFitted } from './fitted.js';
import { campaignOf } from './owncampaign.js';
import { SIBLING } from './tune.js';

export const TIMES = 60;

/**
 * @param {object} what { name, foes: [{ id, count }], heroes: [{ classId, level }], own, sources,
 *   monsters, spells, mechanics, base, times?, pause? }
 * @returns {{ times, level, fell, lost, rounds, left }} how often somebody went
 *   down, how often the party was beaten, how many rounds it took on average, or
 *   { times: 0, left } with the reasons in words
 */
export async function tryFight({ name, foes, heroes, own = [], sources, monsters, spells, mechanics, base, times = TIMES, pause = null }) {
  const known = heroes.filter((h) => SIBLING[h.classId]);
  const classes = [...new Set(known.map((h) => h.classId))];
  if (!classes.length) return { times: 0, left: ['No hero of a class the test campaign knows'] };
  const level = Math.max(1, Math.min(20, Math.round(known.reduce((n, h) => n + (Number(h.level) || 1), 0) / known.length)));
  const { campaign, left } = campaignOf({ name, fights: [{ name, level, foes }], monsters, own, base });
  if (!campaign.levels.length) return { times: 0, level, left };
  const seen = [];
  for (let i = 0; i < times; i += 1) {
    const classId = classes[i % classes.length];
    playFitted({ classId, subclassId: SIBLING[classId], seed: i + 1, sources: { ...sources, homebrew: [] }, monsters, spells, mechanics, campaign, 
      // The log has a line for each blow as well. Only the one at the end of a fight says who was left.
      log: (one) => { if ('wiped' in one) seen.push(one); } });
    if (pause) await pause();
  }
  const of = (is) => seen.filter(is).length;
  return { times: seen.length, level, fell: of((x) => x.fell), lost: of((x) => x.wiped), left,
    rounds: seen.length ? Math.round((seen.reduce((n, x) => n + x.round, 0) / seen.length) * 10) / 10 : 0 };
}

const times = (n) => (n === 1 ? 'once' : n === 2 ? 'twice' : `${n} times`);

/** What is said of it: lines for the DM. */
export function tryWords(got) {
  if (!got.times) return [`It could not be tried. ${got.left.join('. ')}.`];
  return [`Tried ${got.times} times with four heroes of level ${got.level}. They lost ${got.lost ? times(got.lost) : 'not once'}, and somebody went down in ${got.fell || 'none'} of them. About ${got.rounds} rounds.`,
    ...(got.left.length ? [`Left out: ${got.left.join('. ')}.`] : []),
    'A trial, not a promise: standard heroes of your classes on open ground. Your party may do better or worse.'];
}
