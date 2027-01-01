/**
 * The Ready action: what sets it off and what they do then. It stands on the
 * hero's own record as `readied`, so that the DM sees it and it is there on
 * every device of theirs:
 *
 *   { fight, round, when, what, cmd?, spell?: { id, name, level }, now? }
 *
 * `cmd` is the command that is waiting (core/commands.js) and `now` says that
 * the DM let it happen. It is over when their next turn begins. A spell that is
 * held so was paid for when it was readied, and lasts only while they
 * concentrate on it (core/casting.js, `how.ready` and `how.held`).
 */

import { endConcentration } from './engine.js';

const LONG = 120;
const short = (text) => String(text || '').trim().replace(/\s+/g, ' ').slice(0, LONG);

export const readyOf = (fight, { when, what, cmd = null }) => ({ fight: fight.fightId, round: fight.round, when: short(when), what: short(what), ...(cmd ? { cmd } : {}) });

/** What this hero has ready in this fight, or null. `lost`: the spell they held is gone with their Concentration. */
export function readiedIn(hero, fight) {
  const r = hero?.readied;
  if (!r || !fight?.started || r.fight !== fight.fightId) return null;
  return { ...r, lost: Boolean(r.spell) && hero.concentration !== r.spell.name };
}

/** Over: nothing waits any more, and a spell that was held is gone. { hero, events } */
export function readyOver(hero) {
  const { readied, ...rest } = hero;
  return readied?.spell && hero.concentration === readied.spell.name ? endConcentration(rest, 'let go') : { hero: rest, events: [] };
}

/** "when the ogre steps in, casts Hold Person" */
export const readyWords = (r) => `when ${r.when.replace(/^when\s+/i, '')}: ${r.what}`;
