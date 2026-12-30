/**
 * The scale for subclasses: played beside the one of the rules, or beside the
 * level of its own class (judge.js). Its numbers are in subclass-numbers.js.
 *
 * How far off is still level goes by the campaign the answer came from. What it
 * would change is in the answer as judge() gave it (`result.applied`), and what a
 * person is asked about that is in homebrew/balance.js: it has no `offer` here.
 */

import { judge } from '../judge.js';
import { bandOf, idOf, isWritten, WRITTEN } from '../measured.js';
import { SIBLING } from '../tune.js';
import { asScale } from './index.js';
import NUMBERS from './subclass-numbers.js';

/** What is known of a campaign's numbers: { band, alike, any, proof, say, ... }. One of the DM's own goes by the written one. */
export const numbersOf = (campaign = null) => NUMBERS.campaigns[isWritten(campaign) ? WRITTEN : idOf(campaign)];

export default asScale({
  id: 'subclass',
  v: 1,
  for: ['subclass'],
  measures: 'What a hero does in a test campaign from level 1 to 20, beside the same hero with the subclass of the rules',
  data: 'sim/scales/subclass-numbers.js',
  fights: true,
  can: (brew, { own = null } = {}) => (own || SIBLING[String(brew.class || '').toLowerCase()] ? null : 'The rules have no subclass for its class to stand beside.'),
  /** `ctx` is what judge() takes: { campaign, sibling, own, pause }. All it said is in `result`. */
  measure: async (brew, ctx = {}) => {
    const result = await judge(brew, ctx);
    // Another set of dice moves it by no more than this in 19 of 20 cases.
    const about = numbersOf(ctx.campaign).proof.dice.oneAnswer;
    const measured = result.after;
    const known = Number.isFinite(measured);
    return { claimed: 0, measured, low: known ? measured - about : null, high: known ? measured + about : null, atLeast: Boolean(result.left?.length),
      parts: Object.entries(result.axes || {}).map(([id, off]) => ({ id, off })), seen: { left: result.left || [], sure: !result.own || result.own.judged }, forYou: [], result };
  },
  line: (answer) => bandOf(answer.result),
  // What is not weighed could make up for a number that is too low, and a hero no fight can play has no word at all.
  mayJudge: ({ atLeast, seen }) => ({ over: seen.sure, under: seen.sure && !atLeast,
    why: !seen.sure ? 'No fight can play it as itself.' : atLeast ? 'Something in it is not weighed, so nobody can call it weak.' : '' }),
});
