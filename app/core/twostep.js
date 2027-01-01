/**
 * The hit first, then the damage: the rule "hit-first". The dice of both fall
 * together, since a critical hit decides how many there are, and the damage is
 * held back until somebody asks for it. So the DM hears the roll, says hit or
 * miss, and only then is there a number to take off.
 *
 *   attack         { ..., waits: true } and no damage in it
 *   spell_cast     its `hits` with { total, nat, crit, waits: true }
 *   attack_damage  { of: the id of that line, at: which of its hits, parts, damage }
 *                  or { of, at, missed: true }
 *
 * openHits() in fight.js puts the two together again.
 */

import { isOn } from './tablerules.js';

export const hitFirst = (rules) => isOn(rules, 'hit-first', true);

/** The lines of an attack without what it does. */
export const holdBlow = (events) => events.map((ev) => {
  if (ev.type === 'attack' && ev.payload.hit !== false) {
    const { damage, parts, ...rest } = ev.payload;
    return { ...ev, payload: { ...rest, waits: true } };
  }
  if (ev.type === 'crit') { const { damage, ...rest } = ev.payload; return { ...ev, payload: rest }; }
  return ev;
});

/** The same of a spell whose caster rolls to hit: rollSpell()'s answer, as its line in the Story is made from. */
export const holdHits = (res) => ({ ...res, line: res.hits.length ? res.hits.map((h) => `${h.total} to hit`).join(', ') : res.line,
  hits: res.hits.map(({ total, nat, crit }) => ({ total, nat, crit, waits: true, parts: [] })) });

/** What a typed number is, in the kinds of the blow: all of it of the first. */
export const typedParts = (parts, n) => (n === null ? parts : [{ amount: n, type: parts[0]?.type || null }]);

/** The second line. `parts` null: it missed. */
export const blowPayload = (what, of, at, parts) => ({ of, at, weapon: what, ...(parts
  ? { parts: parts.map(({ amount, type }) => ({ amount, type: type || null })), damage: parts.reduce((n, p) => n + p.amount, 0), damageType: parts[0]?.type || null } : { missed: true }) });
